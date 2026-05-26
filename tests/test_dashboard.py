import http.client
import json
import shutil
import subprocess
import threading
import sys
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab import dashboard as dashboard_module
from autosimlab import automation as automation_module
from autosimlab import monitoring as monitoring_module
from autosimlab.dashboard import DashboardService, DashboardSessionController, create_dashboard_handler, render_dashboard_html
from autosimlab.automation import AutomationService, RunRepository, RunSpec
from autosimlab.models import AppConfig, CommandResult, EnsureResult, Profile, SubmissionResult, Target
from autosimlab.scheduler import NodeInfo, QueueInfo, QueueRecommendation, SchedulerSnapshot


class FakeRunner:
    def __init__(self) -> None:
        self.job_state = "Q"
        self.fetch_payloads: dict[str, str] = {}
        self.cancelled_job_ids: list[str] = []

    def run(self, args, *, check=False, input_text=None, timeout=None):
        command = list(args)
        if command[:1] == ["fetch"]:
            local_root = Path(command[2].rstrip("/"))
            local_root.mkdir(parents=True, exist_ok=True)
            payloads = self.fetch_payloads or {
                "job.pbs": "#!/bin/bash\n",
                "SiC.inp": "&GLOBAL\n&END GLOBAL\n",
            }
            for name, content in payloads.items():
                target = local_root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            return CommandResult(returncode=0, stdout="", stderr="")
        if command[:1] == ["ssh"] and "qstat -xf" in command[-1]:
            payload = json.dumps({"Jobs": {"12345.node200": {"job_state": self.job_state}}})
            stdout = "__AUTOSIMLAB_JOB_STATE__:PBS_JSON\n" + payload + "\n"
            return CommandResult(returncode=0, stdout=stdout, stderr="")
        if command[:1] == ["ssh"] and "qdel" in command[-1]:
            self.cancelled_job_ids.append("12345.node200")
            self.job_state = "X"
            return CommandResult(returncode=0, stdout="", stderr="")
        raise AssertionError(f"Unexpected command: {command}")


class FakeBroker:
    def __init__(self, config: AppConfig, *, ensure_ok: bool = True) -> None:
        self.config = config
        self.ensure_ok = ensure_ok
        self.submissions: list[tuple[str, str | None, str | None, str]] = []
        self.runner = FakeRunner()

    def ensure(self, target_name: str):
        return EnsureResult(
            ok=self.ensure_ok,
            target=target_name,
            profile=self.config.target(target_name).vpn_profile,
            actions=["checked"],
            message=None if self.ensure_ok else "VPN unavailable",
        )

    def scheduler_snapshot(self, target_name: str, *, account: str = "default", timeout: float = 30.0):
        return SchedulerSnapshot(
            target=target_name,
            scheduler="slurm",
            queues=[
                QueueInfo(
                    name="cpu",
                    state="up",
                    running_jobs=4,
                    queued_jobs=1,
                    total_nodes=2,
                    idle_nodes=1,
                    busy_nodes=1,
                    cpu_nodes=2,
                    cpu_only_nodes=2,
                    max_node_cpus=64,
                    fullnode_total_nodes=2,
                    fullnode_idle_nodes=1,
                    supports_cpu=True,
                ),
                QueueInfo(
                    name="gpu",
                    state="up",
                    running_jobs=8,
                    queued_jobs=3,
                    total_nodes=2,
                    mixed_nodes=1,
                    busy_nodes=1,
                    cpu_nodes=2,
                    gpu_nodes=2,
                    hybrid_nodes=2,
                    max_node_cpus=64,
                    max_node_gpus=4,
                    fullnode_total_nodes=2,
                    fullnode_mixed_nodes=1,
                    supports_cpu=True,
                    supports_gpu=True,
                    supports_hybrid=True,
                )
            ],
            nodes=[],
            recommendations=[
                QueueRecommendation(
                    resource="any",
                    queue="cpu",
                    reason="1 node group(s) available now (idle + mixed)",
                    idle_nodes=1,
                    queued_jobs=1,
                )
            ],
            fallbacks=[
                QueueRecommendation(
                    resource="any",
                    queue="cpu",
                    reason="All matching queues look busy; this queue currently has the shortest pending backlog",
                    idle_nodes=1,
                    queued_jobs=1,
                )
            ],
        )

    def submit_task_directory(self, target_name, local_dir, *, queue=None, job_name=None, account="default", timestamp=None):
        self.submissions.append((target_name, queue, job_name, local_dir.name))
        return SubmissionResult(
            target=target_name,
            scheduler="slurm",
            queue=queue or "gpu",
            job_name=job_name or local_dir.name,
            job_id="777",
            remote_dir=f"~/autosimlab-runs/{target_name}/20260314-120000-{job_name or local_dir.name}",
            submit_command=f"ssh {target_name} sbatch -p {queue or 'gpu'} job.slurm",
        )

    def build_fetch_command(self, target_name: str, *, remote_path: str, local_path: str, account: str = "default", includes=None):
        return ["fetch", remote_path, local_path]

    def build_login_command(self, target_name: str, account: str = "default", extra=None):
        return ["ssh", target_name, *(extra or [])]


def _config() -> AppConfig:
    return AppConfig(
        profiles={
            "hillstone": Profile(name="hillstone", kind="vpn", backend="gui_app"),
        },
        targets={
            "alpha": Target(
                name="alpha",
                kind="hpc",
                vpn_profile="hillstone",
                scheduler="slurm",
                submit_root="~/autosimlab-runs/alpha",
                description="GPU cluster",
                ssh_alias="alpha",
                submit_command="sbatch",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                    "gpumd": "gpu_fullnode",
                },
            ),
            "notes": Target(
                name="notes",
                kind="misc",
                vpn_profile="hillstone",
            ),
        },
    )


def _automation_config() -> AppConfig:
    return AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )


def _automation_snapshot(target_name: str) -> SchedulerSnapshot:
    return SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )


def _write_cp2k_input_dir(tmp_path: Path, name: str) -> Path:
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
                "    STEPS 10",
                "  &END MD",
                "&END MOTION",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return input_dir


def _automation_dashboard_service(tmp_path: Path) -> tuple[DashboardService, FakeBroker]:
    broker = FakeBroker(_automation_config())
    broker.scheduler_snapshot = lambda target_name: _automation_snapshot(target_name)
    service = DashboardService(broker)
    service.automation = AutomationService(broker, repo=RunRepository(tmp_path / "runs.sqlite3"))
    return service, broker


def _dashboard_service_with_temp_repo(broker: FakeBroker, tmp_path: Path) -> DashboardService:
    service = DashboardService(broker)
    service.automation = AutomationService(broker, repo=RunRepository(tmp_path / "runs.sqlite3"))
    return service


def test_dashboard_service_lists_only_hpc_targets() -> None:
    service = DashboardService(FakeBroker(_config()))
    targets = service.list_targets()
    assert len(targets) == 1
    assert targets[0]["name"] == "alpha"
    assert targets[0]["scheduler"] == "slurm"


def test_dashboard_service_payload_contains_submission_context() -> None:
    service = DashboardService(FakeBroker(_config()))
    payload = service.target_payload("alpha", force_refresh=True)
    assert payload["ensure"]["ok"] is True
    assert payload["resources"]["scheduler"] == "slurm"
    assert payload["submission_context"]["recommended_now"]["queue"] == "cpu"
    assert payload["submission_context"]["fallback_when_full"]["queue"] == "cpu"
    assert payload["template_library"]["summary"]["hpc_targets"] == 1
    assert payload["template_library"]["current_target"]["missing_count"] == 2
    assert payload["monitor_library"]["summary"]["registered_schemas"] >= 1
    assert payload["monitor_library"]["current_target"]["missing_count"] == 1
    assert any(item["kind"] == "cp2k_aimd" for item in payload["monitor_library"]["current_target"]["registered"])
    profiles = {item["name"]: item for item in payload["submission_context"]["task_profiles"]}
    assert profiles["cp2k"]["recommended_now"]["queue"] == "cpu"
    assert profiles["cp2k"]["recommended_ppn"] == 64
    assert profiles["gpumd"]["recommended_now"]["queue"] == "gpu"


def test_dashboard_service_returns_no_resources_when_ensure_fails() -> None:
    service = DashboardService(FakeBroker(_config(), ensure_ok=False))
    payload = service.target_payload("alpha", force_refresh=True)
    assert payload["ensure"]["ok"] is False
    assert payload["resources"] is None


def test_dashboard_service_downgrades_ensure_exceptions_into_payload_failure() -> None:
    broker = FakeBroker(_config())

    def broken_ensure(target_name: str):
        raise RuntimeError("compose conflict")

    broker.ensure = broken_ensure
    service = DashboardService(broker)

    payload = service.target_payload("alpha", force_refresh=True)

    assert payload["ensure"]["ok"] is False
    assert payload["ensure"]["message"] == "compose conflict"
    assert payload["ensure"]["actions"] == ["ensure failed"]
    assert payload["resources"] is None


def test_send_response_bytes_swallows_client_disconnect() -> None:
    class _DisconnectingHandler:
        def __init__(self) -> None:
            self.wfile = self
            self.responses: list[HTTPStatus] = []
            self.headers: list[tuple[str, str]] = []

        def send_response(self, status: HTTPStatus) -> None:
            self.responses.append(status)

        def send_header(self, key: str, value: str) -> None:
            self.headers.append((key, value))

        def end_headers(self) -> None:
            raise BrokenPipeError()

        def write(self, data: bytes) -> None:
            raise AssertionError("write should not run after a disconnected client")

    handler = _DisconnectingHandler()

    dashboard_module._send_response_bytes(
        handler,
        body=b"{}",
        status=HTTPStatus.OK,
        content_type="application/json; charset=utf-8",
        cache_control="no-store",
    )

    assert handler.responses == [HTTPStatus.OK]


def test_dashboard_service_can_save_and_delete_monitor_schema(tmp_path: Path, monkeypatch) -> None:
    schema_path = tmp_path / "monitor_schemas.json"
    monkeypatch.setattr(monitoring_module, "DEFAULT_MONITOR_SCHEMAS_PATH", schema_path)
    service = DashboardService(FakeBroker(_config()))

    saved = service.save_monitor_schema(
        target_name="alpha",
        payload={
            "kind": "gpumd_custom",
            "title": "GPUMD Custom",
            "software": "gpumd",
            "task_family": "generic",
            "progress_kind": "none",
            "progress_label": "Progress",
            "progress_unit": "",
            "running_phase": "running",
            "running_phase_label": "Running",
            "supports_live_curves": False,
            "supports_step_metrics": False,
            "key_metrics": [{"key": "stage", "label": "Stage", "unit": ""}],
            "artifacts": [{"kind": "main_output", "label": "Main Output", "optional": False, "previewable": False}],
        },
    )

    assert saved["schema"]["kind"] == "gpumd_custom"
    assert schema_path.exists()
    payload = service.target_payload("alpha")
    assert payload["monitor_library"]["current_target"]["missing_count"] == 0
    assert any(item["kind"] == "gpumd_custom" for item in payload["monitor_library"]["current_target"]["registered"])

    deleted = service.delete_monitor_schema(target_name="alpha", kind="gpumd_custom")
    assert deleted["monitor_library"]["current_target"]["missing_count"] == 1


def test_dashboard_service_can_preview_task_definition() -> None:
    service = DashboardService(FakeBroker(_config()))
    result = service.preview_monitor_schema(
        payload={
            "kind": "cp2k_single_point_preview",
            "title": "CP2K Single Point Preview",
            "software": "cp2k",
            "task_family": "single_point",
            "priority": 10,
            "input_matchers": {"run_types": ["ENERGY"]},
            "extraction": {
                "artifacts": [{"kind": "main_output", "path_patterns": ["*.out"]}],
                "metrics": [
                    {
                        "key": "energy_current_au",
                        "label": "Energy",
                        "source": "main_output",
                        "mode": "regex_last",
                        "pattern": r"ENERGY\|\s+Total FORCE_EVAL.*?([+-]?\d+(?:\.\d+)?)",
                    },
                    {
                        "key": "scf_warning_count_recent",
                        "label": "SCF Warnings",
                        "source": "main_output",
                        "mode": "count_matches",
                        "pattern": r"SCF run NOT converged",
                    },
                ],
            },
            "health_rules": {
                "rules": [
                    {
                        "when": {"metric": "scf_warning_count_recent", "op": ">", "value": 0},
                        "health_state": "watch",
                        "recommendation": "continue_watch",
                        "reason": "SCF warnings present.",
                    }
                ],
                "default": {"health_state": "healthy", "recommendation": "continue", "reason": "Looks normal."},
            },
            "progress_kind": "none",
            "progress_label": "Progress",
            "progress_unit": "",
            "running_phase": "scf",
            "running_phase_label": "SCF convergence",
            "supports_live_curves": False,
            "supports_step_metrics": False,
            "key_metrics": [{"key": "energy", "label": "Energy", "unit": "a.u."}],
            "artifacts": [{"kind": "main_output", "label": "Main Output", "optional": False, "previewable": False}],
        },
        sample_input_text="&GLOBAL\n  RUN_TYPE ENERGY\n&END GLOBAL\n",
        sample_main_output_text="ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]:    -12.300000000000\nSCF run NOT converged\n",
        sample_stdout_text="",
        sample_artifact_names=["case.out"],
        run_status="running",
    )

    preview = result["preview"]
    assert preview["matched"] is True
    assert preview["values"]["energy_current_au"] == -12.3
    assert preview["values"]["scf_warning_count_recent"] == 1
    assert preview["health"]["health_state"] == "watch"
    assert preview["artifacts"][0]["ready"] is True


def test_render_dashboard_html_includes_mobile_focus_controls(tmp_path: Path) -> None:
    service = _dashboard_service_with_temp_repo(FakeBroker(_config()), tmp_path)

    html = render_dashboard_html(service, "alpha")
    mobile_html = render_dashboard_html(service, "alpha", mobile_mode=True)

    assert 'id="mobileNav"' in html
    assert 'id="mobileRunsButton"' in html
    assert 'id="railToggleButton"' in html
    assert 'id="railBackdrop"' in html
    assert 'data-mobile-focus="submit"' in html
    assert 'id="runsWorkspace"' in html
    assert 'data-mobile-run-view="list"' in html
    assert 'id="runListPane"' in html
    assert 'id="runDetailPane"' in html
    assert 'id="folderZipInput"' in html
    assert 'id="templateZipInput"' in html
    assert 'id="cp2kCifInput"' in html
    assert 'id="cp2kTaskIntentSelect"' not in html
    assert 'id="cp2kMaterialProfileSelect"' not in html
    assert 'id="cp2kParameterOverrideGrid"' in html
    assert 'id="cp2kPolicySummaryGrid"' in html
    assert 'id="cp2kSyncParamsButton"' in html
    assert 'id="cp2kParameterValidation"' in html
    assert 'id="cp2kPreviewButton"' in html
    assert 'id="cp2kInputTextarea"' in html
    assert 'id="cp2kScriptPreview"' in html
    assert "Sampling Decision" in html
    assert "SCF Route Decision" in html
    assert "Route Reasoning" in html
    assert "Structured Validations" in html
    assert 'id="targetRail"><button type="button" class="target-card active"' in html
    assert ">alpha<" in html
    assert "{{INITIAL_TARGET_RAIL}}" not in html
    assert 'window.matchMedia("(max-width: 860px)")' in html
    assert "window.__AUTOSIMLAB_MOBILE_MODE = false;" in html
    assert "window.__AUTOSIMLAB_MOBILE_MODE = true;" in mobile_html
    assert "selectedTask.context_template" not in html
    assert "recommended_params_summary?.provenance_detail" not in html
    assert "recommended_params_summary?.hidden_params" not in html


def test_render_dashboard_html_hides_planner_guidance_copy(tmp_path: Path) -> None:
    service = _dashboard_service_with_temp_repo(FakeBroker(_config()), tmp_path)

    html = render_dashboard_html(service, "alpha")

    assert "Recommendation, Nodes & Queues" in html
    assert ">Recommendation<" in html
    assert ">Nodes & Queues<" in html
    assert "先看当前推荐和 fallback，再往下看节点与队列细节，判断是否需要手动改队列。" not in html
    assert "按当前快照归并 CPU、GPU 和 mixed 节点，便于快速判断资源分布。" not in html
    assert "同一面板里查看队列类型、负载和成员节点，少一次来回切换。" not in html
    assert "Dispatch Decisions" not in html
    assert "Node Layout" not in html
    assert "Queue Details" not in html


def test_render_dashboard_html_moves_submit_hints_into_info_toggles(tmp_path: Path) -> None:
    service = _dashboard_service_with_temp_repo(FakeBroker(_config()), tmp_path)

    html = render_dashboard_html(service, "alpha")

    assert 'id="submissionModeHelp" class="muted"' not in html
    assert 'aria-label="本地任务目录说明"' in html
    assert 'aria-label="本地输入目录说明"' in html
    assert 'id="cp2kBuilderMatrix"' in html
    assert 'id="cp2kDownstreamGoalSelect"' in html
    assert 'id="cp2kPreviousTaskSelect"' in html
    assert 'id="cp2kBuilderMatrixToggle"' in html
    assert 'id="cp2kBuilderPatchToggle"' in html
    assert 'id="cp2kBuilderStage"' in html
    assert 'id="cp2kBuilderMatrixMinimize"' not in html
    assert 'id="cp2kBuilderPatchMinimize"' not in html
    assert "Builder Recipe" not in html
    assert 'id="cp2kRecipeSelect"' in html
    assert "render_context (YAML / JSON)" not in html
    assert 'id="cp2kContextTextarea"' in html
    assert 'aria-label="结构文件说明"' in html
    assert 'aria-label="input.inp 预览说明"' in html
    assert 'renderInfoToggle(modeHelp, "提交方式说明", {wide: true})' in html


def test_initial_planner_render_groups_nodes_and_queue_details(tmp_path: Path) -> None:
    broker = FakeBroker(_config())
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="slurm",
        queues=[
            QueueInfo(
                name="cpu",
                state="up",
                running_jobs=4,
                queued_jobs=1,
                total_nodes=1,
                idle_nodes=1,
                cpu_nodes=1,
                cpu_only_nodes=1,
                max_node_cpus=64,
                supports_cpu=True,
            ),
            QueueInfo(
                name="gpu",
                state="up",
                running_jobs=8,
                queued_jobs=3,
                total_nodes=2,
                idle_nodes=1,
                mixed_nodes=1,
                cpu_nodes=2,
                gpu_nodes=2,
                hybrid_nodes=2,
                max_node_cpus=64,
                max_node_gpus=4,
                supports_cpu=True,
                supports_gpu=True,
                supports_hybrid=True,
            ),
        ],
        nodes=[
            NodeInfo(name="cpu01", queues=["cpu"], state="idle", cpus_total=64, idle=True, available=True),
            NodeInfo(
                name="gpu01",
                queues=["gpu"],
                state="mix",
                cpus_total=64,
                cpus_allocated=32,
                gpus_total=4,
                gpus_allocated=2,
                mixed=True,
                available=True,
            ),
            NodeInfo(name="gpu02", queues=["gpu"], state="idle", cpus_total=64, gpus_total=4, idle=True, available=True),
        ],
        recommendations=[
            QueueRecommendation(resource="any", queue="cpu", reason="1 node group(s) available now (idle + mixed)")
        ],
        fallbacks=[
            QueueRecommendation(
                resource="any",
                queue="gpu",
                reason="All matching queues look busy; this queue currently has the shortest pending backlog",
            )
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    payload = service.target_payload("alpha", force_refresh=True)

    bucket_html = dashboard_module._render_initial_buckets(payload)
    recommendation_html = dashboard_module._render_initial_recommendations(payload)
    queue_table_html = dashboard_module._render_initial_queue_table(payload)

    assert "CPU · 1" in bucket_html
    assert "cpu01" in bucket_html
    assert "GPU · 2" in bucket_html
    assert "gpu01, gpu02" in bucket_html
    assert "Mixed · 1" in bucket_html
    assert "Current Recommendation" in recommendation_html
    assert "Fallback" in recommendation_html
    assert "当前还有 1 组节点可用（idle + mixed）" in recommendation_html
    assert "匹配队列都比较忙，这个队列当前排队最短" in recommendation_html
    assert "运行 8 / 排队 3" in queue_table_html
    assert "2 total / 1 idle / 1 mixed / 0 busy" in queue_table_html
    assert "CPU+GPU" in queue_table_html
    assert "gpu01, gpu02" in queue_table_html


def test_rendered_dashboard_script_is_valid_javascript(tmp_path: Path) -> None:
    node = shutil.which("node")
    if not node:
        return
    service = _dashboard_service_with_temp_repo(FakeBroker(_config()), tmp_path)
    html = render_dashboard_html(service, "alpha")
    scripts: list[str] = []
    search_from = 0
    while True:
        start = html.find("<script>", search_from)
        if start < 0:
            break
        body_start = start + len("<script>")
        end = html.find("</script>", body_start)
        assert end >= 0
        scripts.append(html[body_start:end])
        search_from = end + len("</script>")
    assert len(scripts) >= 2
    with NamedTemporaryFile("w", encoding="utf-8", suffix=".js", delete=False) as handle:
        handle.write(scripts[-1])
        temp_js = handle.name
    try:
        subprocess.run([node, "--check", temp_js], check=True, capture_output=True, text=True)
    finally:
        Path(temp_js).unlink(missing_ok=True)


def test_render_dashboard_html_includes_compact_scf_panel_labels(tmp_path: Path) -> None:
    service = _dashboard_service_with_temp_repo(FakeBroker(_config()), tmp_path)

    html = render_dashboard_html(service, "alpha")

    assert 'renderRunDetailSection("decision", "Assessment"' in html
    assert 'renderRunDetailSection("main-progress", "Main Progress", mainProgressSummary, mainProgressContent, false)' in html
    assert 'renderRunDetailSection("analysis", "Analysis", summaryPath ? "Summary, tables, and generated figures." : "No analysis outputs yet.", content, false);' in html
    assert 'renderRunDetailSection("electronic", "SCF", "", electronicContent, true, "primary")' in html
    assert 'renderRunDetailSection(`aimd-${aimdSection.id}`, aimdSection.label, aimdSection.summary, aimdSection.content, false, "primary")' in html
    assert 'sectionOrder: ["temperature", "energy", "pressure", "cell", "trajectory", "other"]' in html
    assert 'if (ensemble === "npt") {' in html
    assert 'const cellObservableSection = cellOptTask' in html
    assert "window.selectTarget = (name) => {" in html
    assert "loadSnapshot();" in html
    assert "loadTargets().then(() => {" in html
    assert "Diagnostics Summary" in html
    assert 'renderRunDetailSection("diagnostics", "Diagnostics"' not in html
    assert html.index("const diagnosticsContent = hasLive ?") < html.index("${diagnosticsContent}")
    assert "平均迭代数 ± 波动" in html
    assert "run-key-item-primary" in html
    assert "run-key-item-warning" in html
    assert "run-key-item-critical" in html
    assert "select-electronic-tab" in html
    assert '"focus", electronicTabs' in html
    assert "重点" in html
    assert "诊断" in html
    assert "参数" in html
    assert "最近一轮结果" in html
    assert "对正在跑的任务，更该优先看迭代数、接近上限比例和未收敛轮数" in html
    assert html.index("未收敛轮数") < html.index("最近一轮结果")
    assert "SCF 收敛是否顺利、稳定，以及这些指标怎么读。" not in html
    assert "这里看的主要是电子自洽（SCF）是否顺利、是否稳定" not in html


def test_dashboard_service_submit_uploaded_task_uses_folder_name_and_queue() -> None:
    service = DashboardService(FakeBroker(_config()))
    uploads = [
        {"filename": "aimd-case/job.slurm", "file": _bytes_file(b"#!/bin/bash\n")},
        {"filename": "aimd-case/input.inp", "file": _bytes_file(b"&GLOBAL\n")},
        {"filename": "aimd-case/slurm-123.out", "file": _bytes_file(b"old output\n")},
    ]

    payload = service.submit_uploaded_task("alpha", uploads, queue="gpu", job_name="", task_profile="gpumd")
    assert payload["job_id"] == "777"
    assert payload["queue"] == "gpu"
    assert payload["job_name"] == "aimd-case"
    assert payload["task_profile"] == "gpumd"


def test_dashboard_service_submit_uploaded_task_uses_task_profile_recommendation_when_queue_missing() -> None:
    service = DashboardService(FakeBroker(_config()))
    uploads = [
        {"filename": "aimd-case/job.slurm", "file": _bytes_file(b"#!/bin/bash\n")},
        {"filename": "aimd-case/input.inp", "file": _bytes_file(b"&GLOBAL\n")},
    ]

    payload = service.submit_uploaded_task("alpha", uploads, queue=None, job_name="", task_profile="cp2k")
    assert payload["queue"] == "cpu"
    assert payload["task_profile"] == "cp2k"


def test_dashboard_service_submit_uploaded_task_accepts_single_zip_package() -> None:
    service = DashboardService(FakeBroker(_config()))
    uploads = [
        {
            "filename": "aimd-case.zip",
            "file": _bytes_file(
                _zip_bytes(
                    {
                        "job.slurm": b"#!/bin/bash\n",
                        "input.inp": b"&GLOBAL\n",
                    }
                )
            ),
        }
    ]

    payload = service.submit_uploaded_task("alpha", uploads, queue="gpu", job_name="", task_profile="gpumd")
    assert payload["job_id"] == "777"
    assert payload["queue"] == "gpu"
    assert payload["job_name"] == "aimd-case"


def test_dashboard_service_submit_uploaded_task_accepts_single_scheduler_suffix_script() -> None:
    service = DashboardService(FakeBroker(_config()))
    uploads = [
        {"filename": "aimd-case/run.slurm", "file": _bytes_file(b"#!/bin/bash\n")},
        {"filename": "aimd-case/input.inp", "file": _bytes_file(b"&GLOBAL\n")},
    ]

    payload = service.submit_uploaded_task("alpha", uploads, queue="gpu", job_name="", task_profile="gpumd")
    assert payload["job_id"] == "777"
    assert payload["queue"] == "gpu"
    assert payload["task_profile"] == "gpumd"


def test_dashboard_service_submit_uploaded_task_requires_expected_script() -> None:
    service = DashboardService(FakeBroker(_config()))
    uploads = [
        {"filename": "aimd-case/input.inp", "file": _bytes_file(b"&GLOBAL\n")},
    ]
    try:
        service.submit_uploaded_task("alpha", uploads, queue="gpu", job_name="aimd-case", task_profile="gpumd")
    except Exception as exc:
        assert "job.slurm" in str(exc)
    else:
        raise AssertionError("Expected submit validation error")


def test_dashboard_post_submit_endpoint_returns_job_id() -> None:
    service = DashboardService(FakeBroker(_config()))
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        body, content_type = _multipart_payload(
            fields={"queue": "gpu", "job_name": "aimd-case", "task_profile": "gpumd"},
            files=[
                ("files", "aimd-case/job.slurm", b"#!/bin/bash\n"),
                ("files", "aimd-case/input.inp", b"&GLOBAL\n"),
            ],
        )
        conn.request("POST", "/api/targets/alpha/submit", body=body, headers={"Content-Type": content_type})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["job_id"] == "777"
        assert payload["queue"] == "gpu"
        assert payload["task_profile"] == "gpumd"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_service_submit_task_auto_uses_direct_when_script_exists() -> None:
    service = DashboardService(FakeBroker(_config()))
    uploads = [
        {"filename": "aimd-case/run.slurm", "file": _bytes_file(b"#!/bin/bash\n")},
        {"filename": "aimd-case/input.inp", "file": _bytes_file(b"&GLOBAL\n")},
    ]

    payload = service.submit_task("alpha", uploads, mode="auto", queue="gpu", job_name="", task_profile="gpumd")
    assert payload["job_id"] == "777"
    assert payload["queue"] == "gpu"
    assert payload["task_profile"] == "gpumd"


def test_dashboard_post_submit_task_endpoint_supports_direct_mode() -> None:
    service = DashboardService(FakeBroker(_config()))
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        body, content_type = _multipart_payload(
            fields={"mode": "direct", "queue": "gpu", "job_name": "aimd-case", "task_profile": "gpumd"},
            files=[
                ("files", "aimd-case/job.slurm", b"#!/bin/bash\n"),
                ("files", "aimd-case/input.inp", b"&GLOBAL\n"),
            ],
        )
        conn.request("POST", "/api/targets/alpha/submit-task", body=body, headers={"Content-Type": content_type})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["job_id"] == "777"
        assert payload["queue"] == "gpu"
        assert payload["task_profile"] == "gpumd"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_session_controller_stops_after_disconnect_grace() -> None:
    controller = DashboardSessionController(
        heartbeat_interval_seconds=2.0,
        heartbeat_timeout_seconds=20.0,
        disconnect_grace_seconds=5.0,
        startup_timeout_seconds=60.0,
        started_at=0.0,
    )

    controller.record_heartbeat(now=1.0)
    assert controller.should_stop(now=4.0) is False

    controller.note_disconnect(now=10.0)
    assert controller.should_stop(now=14.9) is False
    assert controller.should_stop(now=15.1) is True


def test_session_controller_stops_when_no_client_connects() -> None:
    controller = DashboardSessionController(
        heartbeat_interval_seconds=2.0,
        heartbeat_timeout_seconds=20.0,
        disconnect_grace_seconds=5.0,
        startup_timeout_seconds=30.0,
        started_at=0.0,
    )

    assert controller.should_stop(now=29.0) is False
    assert controller.should_stop(now=30.1) is True


def test_session_controller_keep_running_mode_consumes_idle_timeout_once_per_session() -> None:
    controller = DashboardSessionController(
        heartbeat_interval_seconds=2.0,
        heartbeat_timeout_seconds=20.0,
        disconnect_grace_seconds=5.0,
        startup_timeout_seconds=30.0,
        stop_server_on_timeout=False,
        started_at=0.0,
    )

    assert controller.should_stop(now=30.1) is False
    assert controller.consume_timeout(now=30.1) is False

    controller.record_heartbeat(now=40.0)
    assert controller.consume_timeout(now=59.9) is False
    assert controller.consume_timeout(now=60.1) is True
    assert controller.consume_timeout(now=60.2) is False

    controller.record_heartbeat(now=90.0)
    assert controller.consume_timeout(now=110.1) is True


def test_session_controller_snapshot_reports_session_state() -> None:
    controller = DashboardSessionController(
        heartbeat_interval_seconds=2.0,
        heartbeat_timeout_seconds=20.0,
        disconnect_grace_seconds=5.0,
        startup_timeout_seconds=30.0,
        stop_server_on_timeout=False,
        started_at=0.0,
    )

    snapshot = controller.snapshot(now=10.0)
    assert snapshot["seen_heartbeat"] is False
    assert snapshot["timeout_consumed"] is False
    assert snapshot["timed_out"] is False

    controller.record_heartbeat(now=40.0)
    snapshot = controller.snapshot(now=41.0)
    assert snapshot["seen_heartbeat"] is True
    assert snapshot["timeout_consumed"] is False
    assert snapshot["heartbeat_age_seconds"] == 1.0

    assert controller.consume_timeout(now=60.1) is True
    snapshot = controller.snapshot(now=60.1)
    assert snapshot["seen_heartbeat"] is False
    assert snapshot["timeout_consumed"] is True


def test_dashboard_session_endpoints_update_controller() -> None:
    service = DashboardService(FakeBroker(_config()))
    controller = DashboardSessionController(
        heartbeat_interval_seconds=2.0,
        heartbeat_timeout_seconds=20.0,
        disconnect_grace_seconds=5.0,
        startup_timeout_seconds=60.0,
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service, controller))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("POST", "/api/session/heartbeat", body=b"{}", headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        assert response.status == 200
        response.read()
        assert controller.last_heartbeat_at is not None

        conn.request("POST", "/api/session/disconnect", body=b"{}", headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        assert response.status == 200
        response.read()
        assert controller.disconnect_requested_at is not None
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_watch_dashboard_session_runs_stop_hook_before_shutdown(monkeypatch) -> None:
    controller = DashboardSessionController(heartbeat_interval_seconds=0.1)
    events: list[str] = []

    class DummyServer:
        def shutdown(self) -> None:
            events.append("shutdown")

    monkeypatch.setattr(dashboard_module.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(controller, "consume_timeout", lambda now=None: True)

    dashboard_module._watch_dashboard_session(
        DummyServer(),
        controller,
        session_stop_hook=lambda: events.append("hook"),
    )

    assert events == ["hook", "shutdown"]


def test_watch_dashboard_session_keeps_server_running_in_idle_cleanup_mode(monkeypatch) -> None:
    controller = DashboardSessionController(
        heartbeat_interval_seconds=0.1,
        stop_server_on_timeout=False,
    )
    events: list[str] = []

    class DummyServer:
        def shutdown(self) -> None:
            events.append("shutdown")

    class LoopStop(RuntimeError):
        pass

    calls = 0

    def fake_consume_timeout(*, now=None) -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            return True
        raise LoopStop()

    monkeypatch.setattr(dashboard_module.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(controller, "consume_timeout", fake_consume_timeout)

    try:
        dashboard_module._watch_dashboard_session(
            DummyServer(),
            controller,
            session_stop_hook=lambda: events.append("hook"),
        )
    except LoopStop:
        pass

    assert events == ["hook"]


def test_dashboard_service_exposes_generated_templates_for_zstu_targets() -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                    "vasp": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="gpu",
                state="up",
                time_limit="240:00:00",
                gpu_nodes=4,
                hybrid_nodes=4,
                max_node_cpus=64,
                max_node_gpus=4,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=1,
                supports_cpu=True,
                supports_gpu=True,
                supports_hybrid=True,
            ),
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=10,
                cpu_only_nodes=10,
                max_node_cpus=64,
                fullnode_total_nodes=10,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
            QueueRecommendation(resource="gpu", queue="gpu", reason="ok"),
            QueueRecommendation(resource="hybrid", queue="gpu", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
            QueueRecommendation(resource="gpu", queue="gpu", reason="ok"),
            QueueRecommendation(resource="hybrid", queue="gpu", reason="ok"),
        ],
    )
    service = DashboardService(broker)
    payload = service.target_payload("zstu_grjin", force_refresh=True)
    softwares = {item["software"] for item in payload["generated_templates"]}
    assert softwares == {"cp2k", "vasp"}
    generated = {item["software"]: item for item in payload["generated_templates"]}
    assert generated["cp2k"]["recommended_queue"] == "sugon"
    assert generated["cp2k"]["recommended_ppn"] == 64
    assert any(item["task_id"] == "band_structure_kpath" for item in payload["cp2k_task_catalog"])
    assert all(item.get("context_template", "") == "" for item in payload["cp2k_task_catalog"])
    assert payload["cp2k_input_builder"]["system_profiles"]
    assert payload["cp2k_input_builder"]["motherboards"]
    assert payload["cp2k_input_builder"]["task_blueprints"]
    assert payload["cp2k_input_builder"]["task_blueprint_registry"]
    assert payload["cp2k_input_builder"]["support_status_labels"]["compat_reuse"] == "Compat Reuse"
    assert payload["template_library"]["current_target"]["configured_count"] == 2


def test_dashboard_service_caches_target_payload_until_forced_refresh() -> None:
    broker = FakeBroker(_config())
    ensure_calls = 0
    snapshot_calls = 0
    original_ensure = broker.ensure
    original_snapshot = broker.scheduler_snapshot

    def counted_ensure(target_name: str):
        nonlocal ensure_calls
        ensure_calls += 1
        return original_ensure(target_name)

    def counted_snapshot(target_name: str, *, account: str = "default", timeout: float = 30.0):
        nonlocal snapshot_calls
        snapshot_calls += 1
        return original_snapshot(target_name, account=account, timeout=timeout)

    broker.ensure = counted_ensure
    broker.scheduler_snapshot = counted_snapshot
    service = DashboardService(broker)

    def schedule_pending_refresh(target_name: str) -> bool:
        service._target_payload_refreshing.add(target_name)
        return True

    service._schedule_target_payload_refresh = schedule_pending_refresh

    first = service.target_payload("alpha")
    forced = service.target_payload("alpha", force_refresh=True)
    second = service.target_payload("alpha")

    assert ensure_calls == 1
    assert snapshot_calls == 1
    assert first["snapshot_meta"]["cached"] is False
    assert first["snapshot_meta"]["pending"] is True
    assert first["snapshot_meta"]["refreshing"] is True
    assert second["snapshot_meta"]["cached"] is True
    assert second["snapshot_meta"]["pending"] is False
    assert second["snapshot_meta"]["refreshing"] is False
    assert forced["snapshot_meta"]["cached"] is False
    assert forced["snapshot_meta"]["pending"] is False


def test_dashboard_service_submit_generated_task_builds_script_and_submits(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
            QueueInfo(
                name="gpu",
                state="up",
                time_limit="240:00:00",
                gpu_nodes=4,
                hybrid_nodes=4,
                max_node_cpus=64,
                max_node_gpus=4,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=1,
                supports_cpu=True,
                supports_gpu=True,
                supports_hybrid=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
            QueueRecommendation(resource="gpu", queue="gpu", reason="ok"),
            QueueRecommendation(resource="hybrid", queue="gpu", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
            QueueRecommendation(resource="gpu", queue="gpu", reason="ok"),
            QueueRecommendation(resource="hybrid", queue="gpu", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    uploads = [
        {"filename": "case/SiC.inp", "file": _bytes_file(b"&GLOBAL\n")},
        {"filename": "case/SiC.cif", "file": _bytes_file(b"data\n")},
    ]
    payload = service.submit_generated_task(
        "zstu_grjin",
        uploads,
        software="cp2k",
        queue=None,
        job_name="sic-cp2k",
        task_profile=None,
        ppn=None,
        walltime=None,
        input_file="SiC.inp",
    )
    assert payload["software"] == "cp2k"
    assert payload["queue"] == "sugon"
    assert payload["job_id"] == "777"
    assert payload["ppn"] == 64


def test_dashboard_service_submit_generated_task_infers_software_from_uploaded_files(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                    "vasp": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    uploads = [
        {"filename": "case/SiC.inp", "file": _bytes_file(b"&GLOBAL\n")},
        {"filename": "case/SiC.cif", "file": _bytes_file(b"data\n")},
    ]
    payload = service.submit_generated_task(
        "zstu_grjin",
        uploads,
        software=None,
        queue=None,
        job_name="sic-cp2k",
        task_profile=None,
        ppn=None,
        walltime=None,
        input_file=None,
    )
    assert payload["software"] == "cp2k"
    assert payload["queue"] == "sugon"
    assert payload["job_id"] == "777"


def test_dashboard_service_submit_generated_task_accepts_prefixed_input_file_value(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    uploads = [
        {"filename": "cp2k_test/md.inp", "file": _bytes_file(b"&GLOBAL\n")},
        {"filename": "cp2k_test/coord.xyz", "file": _bytes_file(b"2\nSi C\n")},
    ]
    payload = service.submit_generated_task(
        "zstu_grjin",
        uploads,
        software="cp2k",
        queue=None,
        job_name="sic-cp2k",
        task_profile=None,
        ppn=None,
        walltime=None,
        input_file="cp2k_test/md.inp",
    )
    assert payload["software"] == "cp2k"
    assert payload["queue"] == "sugon"
    assert payload["job_id"] == "777"


def test_dashboard_service_submit_generated_task_builds_slurm_cp2k_script_for_gengzi(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "hillstone": Profile(name="hillstone", kind="vpn", backend="gui_app"),
        },
        targets={
            "gengzi": Target(
                name="gengzi",
                kind="hpc",
                vpn_profile="hillstone",
                scheduler="slurm",
                submit_root="~/autosimlab-runs/gengzi",
                ssh_alias="gengzi",
                submit_command="sbatch",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="slurm",
        queues=[
            QueueInfo(
                name="cpu",
                state="up",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="cpu", reason="ok"),
            QueueRecommendation(resource="cpu", queue="cpu", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="cpu", reason="ok"),
            QueueRecommendation(resource="cpu", queue="cpu", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    uploads = [
        {"filename": "case/SiC.inp", "file": _bytes_file(b"&GLOBAL\n")},
        {"filename": "case/coord.xyz", "file": _bytes_file(b"2\nSi C\n")},
    ]
    payload = service.submit_generated_task(
        "gengzi",
        uploads,
        software="cp2k",
        queue=None,
        job_name="sic-cp2k",
        task_profile=None,
        ppn=None,
        walltime=None,
        input_file="SiC.inp",
    )
    assert payload["software"] == "cp2k"
    assert payload["queue"] == "cpu"
    assert payload["job_id"] == "777"
    assert payload["generated_script_name"] == "job.slurm"


def test_dashboard_service_submit_generated_task_creates_automation_run_for_cp2k(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "hillstone": Profile(name="hillstone", kind="vpn", backend="gui_app"),
        },
        targets={
            "gengzi": Target(
                name="gengzi",
                kind="hpc",
                vpn_profile="hillstone",
                scheduler="slurm",
                submit_root="~/autosimlab-runs/gengzi",
                ssh_alias="gengzi",
                submit_command="sbatch",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="slurm",
        queues=[
            QueueInfo(
                name="cpu",
                state="up",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="cpu", reason="ok"),
            QueueRecommendation(resource="cpu", queue="cpu", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="cpu", reason="ok"),
            QueueRecommendation(resource="cpu", queue="cpu", reason="ok"),
        ],
    )
    service = DashboardService(broker)
    service.automation = AutomationService(broker, repo=RunRepository(tmp_path / "runs.sqlite3"))
    uploads = [
        {"filename": "case/SiC.inp", "file": _bytes_file(b"&GLOBAL\n  RUN_TYPE ENERGY\n&END GLOBAL\n")},
        {"filename": "case/coord.xyz", "file": _bytes_file(b"2\nSi C\n")},
    ]
    payload = service.submit_generated_task(
        "gengzi",
        uploads,
        software="cp2k",
        queue=None,
        job_name="sic-cp2k",
        task_profile=None,
        ppn="1",
        walltime="00:05:00",
        input_file="SiC.inp",
    )
    assert payload["software"] == "cp2k"
    assert payload["queue"] == "cpu"
    assert payload["job_id"] == "777"
    assert payload["generated_script_name"] == "job.slurm"
    assert payload["run_id"]
    runs = service.automation.list_runs()
    assert runs[0]["run_id"] == payload["run_id"]
    assert runs[0]["job_id"] == "777"


def test_dashboard_service_submit_task_auto_generates_when_script_missing(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    uploads = [
        {"filename": "case/SiC.inp", "file": _bytes_file(b"&GLOBAL\n")},
        {"filename": "case/SiC.cif", "file": _bytes_file(b"data\n")},
    ]

    payload = service.submit_task(
        "zstu_grjin",
        uploads,
        mode="auto",
        software="cp2k",
        queue=None,
        job_name="sic-cp2k",
        task_profile=None,
        ppn=None,
        walltime=None,
        input_file="SiC.inp",
    )
    assert payload["software"] == "cp2k"
    assert payload["queue"] == "sugon"
    assert payload["job_id"] == "777"
    assert payload["ppn"] == 64


def test_dashboard_service_submit_task_auto_normalizes_pbs_walltime(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    uploads = [
        {"filename": "case/SiC.inp", "file": _bytes_file(b"&GLOBAL\n")},
    ]

    payload = service.submit_task(
        "zstu_grjin",
        uploads,
        mode="auto",
        software="cp2k",
        queue="sugon",
        job_name="sic-cp2k",
        task_profile="cp2k",
        ppn="64",
        walltime="5-00:00:00",
        input_file="SiC.inp",
    )

    assert payload["walltime"] == "120:00:00"


def test_dashboard_service_submit_task_auto_inferrs_template_when_script_missing(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                    "vasp": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    uploads = [
        {"filename": "case/SiC.inp", "file": _bytes_file(b"&GLOBAL\n")},
        {"filename": "case/SiC.cif", "file": _bytes_file(b"data\n")},
    ]
    payload = service.submit_task(
        "zstu_grjin",
        uploads,
        mode="auto",
        software=None,
        queue=None,
        job_name="sic-cp2k",
        task_profile=None,
        ppn=None,
        walltime=None,
        input_file=None,
    )
    assert payload["software"] == "cp2k"
    assert payload["queue"] == "sugon"
    assert payload["job_id"] == "777"


def test_dashboard_post_submit_task_endpoint_supports_generated_mode(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        body, content_type = _multipart_payload(
            fields={"mode": "generated", "software": "cp2k", "job_name": "sic-cp2k", "input_file": "SiC.inp"},
            files=[
                ("files", "case/SiC.inp", b"&GLOBAL\n"),
                ("files", "case/SiC.cif", b"data\n"),
            ],
        )
        conn.request("POST", "/api/targets/zstu_grjin/submit-task", body=body, headers={"Content-Type": content_type})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["job_id"] == "777"
        assert payload["queue"] == "sugon"
        assert payload["software"] == "cp2k"
        assert payload["ppn"] == 64
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_post_submit_cp2k_spec_endpoint_supports_task_catalog_runs(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={
            "easyconnect": Profile(name="easyconnect", kind="vpn", backend="gui_app"),
        },
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="easyconnect",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={
                    "default": "any",
                    "cp2k": "cpu_fullnode_flexible",
                },
            )
        },
    )
    broker = FakeBroker(config)
    broker.scheduler_snapshot = lambda target_name: SchedulerSnapshot(
        target=target_name,
        scheduler="pbs",
        queues=[
            QueueInfo(
                name="sugon",
                state="up",
                time_limit="120:00:00",
                cpu_nodes=4,
                cpu_only_nodes=4,
                max_node_cpus=64,
                fullnode_total_nodes=4,
                fullnode_idle_nodes=2,
                supports_cpu=True,
            ),
        ],
        nodes=[],
        recommendations=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
        fallbacks=[
            QueueRecommendation(resource="any", queue="sugon", reason="ok"),
            QueueRecommendation(resource="cpu", queue="sugon", reason="ok"),
        ],
    )
    service = _dashboard_service_with_temp_repo(broker, tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        context_text = (ROOT / "tests" / "fixtures" / "cp2k" / "render_contexts" / "band_structure_kpath.yaml").read_text(encoding="utf-8")
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/targets/zstu_grjin/submit-cp2k-spec",
            body=json.dumps({"task_id": "band_structure_kpath", "context_text": context_text}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["task_id"] == "band_structure_kpath"
        assert payload["software"] == "cp2k"
        assert payload["queue"] == "sugon"
        assert payload["run_id"]
        assert payload["job_id"] == "777"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_post_submit_task_endpoint_supports_auto_mode() -> None:
    service = DashboardService(FakeBroker(_config()))
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        body, content_type = _multipart_payload(
            fields={"mode": "auto", "queue": "gpu", "job_name": "aimd-case", "task_profile": "gpumd"},
            files=[
                ("files", "aimd-case/run.slurm", b"#!/bin/bash\n"),
                ("files", "aimd-case/input.inp", b"&GLOBAL\n"),
            ],
        )
        conn.request("POST", "/api/targets/alpha/submit-task", body=body, headers={"Content-Type": content_type})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["job_id"] == "777"
        assert payload["queue"] == "gpu"
        assert payload["task_profile"] == "gpumd"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_service_preview_cp2k_spec_task_from_cif(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="geo_opt_periodic_gamma_ot",
        queue=None,
        job_name="sic-geoopt",
        ppn=None,
        walltime=None,
        project_name="sic-preview",
    )

    assert payload["task_id"] == "geo_opt_periodic_gamma_ot"
    assert payload["project"] == "sic-preview"
    assert payload["script_name"] == "job.pbs"
    assert "PROJECT sic-preview" in payload["rendered_input"]
    assert payload["structure_summary"]["formula"]
    assert payload["context_text"]
    assert payload["periodicity_recommendation"]["recommended_periodicity"] == "XYZ"
    assert payload["material_profile"]["profile"]
    assert payload["precision_policy"]["label"]
    assert payload["task_advice"]["fit"]
    assert payload["derived_profile_summary"]["system_profile"] == "bulk_3d_nonmetal"
    assert payload["recommended_params_summary"]["scf"]["cutoff_ry"] == payload["precision_policy"]["cutoff_ry"]
    assert payload["recommended_params_summary"]["hidden_params"]["SAMPLING_MODE"] == "gamma_like"
    assert payload["policy_output"]["task_id"] == payload["task_id"]
    assert payload["route_decision"]["sampling_mode"]
    assert payload["route_decision"]["scf_route"]
    assert payload["route_decision"]["estimated_kmesh"]["label"]
    assert payload["route_decision"]["route_reasoning"]
    assert payload["policy_output"]["route_decision"]["sampling_mode"] == payload["route_decision"]["sampling_mode"]


def test_dashboard_service_preview_cp2k_spec_task_from_poscar(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/POSCAR", "file": _bytes_file(_poscar_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="geo_opt_periodic_gamma_ot",
        queue=None,
        job_name="sic-poscar",
        ppn=None,
        walltime=None,
        project_name="sic-poscar",
    )

    assert payload["task_id"] == "geo_opt_periodic_gamma_ot"
    assert payload["structure_summary"]["source_file"] == "POSCAR"
    assert payload["structure_summary"]["source_format"] == "poscar"
    assert payload["periodicity_recommendation"]["recommended_periodicity"] == "XYZ"
    assert "PROJECT sic-poscar" in payload["rendered_input"]


def test_dashboard_normalize_cp2k_flat_context_backfills_migrated_policy_fields(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)

    normalized = service._normalize_cp2k_submission_context(
        "aimd_nvt_gamma",
        {
            "PROJECT": "aimd-manual",
            "PERIODICITY": "XYZ",
        },
    )

    assert normalized["SCF_GUESS"] == "RESTART"
    assert normalized["NGRIDS"] == 5
    assert normalized["EPS_DEFAULT"] == "1.0E-12"
    assert normalized["QS_EXTRAPOLATION"] == "ASPC"
    assert normalized["QS_EXTRAPOLATION_ORDER"] == 3


def test_dashboard_service_preview_cp2k_spec_task_auto_selects_task(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id=None,
        queue=None,
        job_name="sic-auto",
        ppn=None,
        walltime=None,
        project_name="sic-auto",
    )

    assert payload["task_selection"]["mode"] == "auto"
    assert payload["task_id"] in {"geo_opt_crystal_kpoints", "geo_opt_periodic_gamma_ot"}


def test_dashboard_service_preview_cp2k_spec_task_auto_selects_band_from_intent(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id=None,
        task_intent="band",
        queue=None,
        job_name="sic-band",
        ppn=None,
        walltime=None,
        project_name="sic-band",
    )

    assert payload["task_selection"]["mode"] == "auto"
    assert payload["task_selection"]["intent"] == "band"
    assert payload["task_id"] == "band_structure_kpath"


def test_dashboard_service_preview_cp2k_spec_task_applies_parameter_overrides(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="sp_periodic_kpoints_smearing",
        task_intent=None,
        parameter_overrides={"KX": "7", "KY": "5", "KZ": "3", "CUTOFF_RY": "900"},
        queue=None,
        job_name="sic-static",
        ppn=None,
        walltime=None,
        project_name="sic-static",
    )

    assert payload["parameter_values"]["KX"] == 7
    assert payload["parameter_values"]["CUTOFF_RY"] == 900
    assert "SCHEME MONKHORST-PACK 7 5 3" in payload["rendered_input"]


def test_dashboard_service_preview_cp2k_spec_task_supports_builder_selection(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id=None,
        task_intent=None,
        parameter_overrides=None,
        material_profile=None,
        system_profile="bulk_3d_nonmetal",
        task_blueprint="geo_opt",
        patch_ids=["tight_mgrid", "d3bj"],
        recipe_id="bulk_nonmetal_geo_opt",
        queue=None,
        job_name="sic-builder",
        ppn=None,
        walltime=None,
        project_name="sic-builder",
    )

    assert payload["assembly"]["mode"] == "builder"
    assert payload["assembly"]["task_blueprint"] == "geo_opt"
    assert payload["assembly"]["resolved_task_id"] == payload["task_id"]
    assert payload["assembly"]["abstract_contract_family"] == "geometry_optimization"
    assert payload["assembly"]["support_status"] == "supported_now"
    assert payload["parameter_provenance"]["CUTOFF_RY"] == "patch:tight_mgrid"
    assert payload["derived_profile_summary"]["material_profile"] == "bulk_small_cell_crystal"
    assert "TYPE DFTD3(BJ)" in payload["rendered_input"]


def test_dashboard_service_preview_cp2k_spec_task_returns_workflow_plan_metadata(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="geo_opt_crystal_kpoints",
        task_intent=None,
        parameter_overrides=None,
        material_profile=None,
        system_profile=None,
        task_blueprint=None,
        patch_ids=None,
        recipe_id=None,
        previous_task_blueprint="geo_opt",
        downstream_goal="dos_pdos",
        queue=None,
        job_name="sic-flow",
        ppn=None,
        walltime=None,
        project_name="sic-flow",
    )

    assert payload["workflow_plan"]["restart_mode"] == "independent"
    assert any(step["task_blueprint"] == "energy_force" for step in payload["workflow_plan"]["next_steps"])
    assert payload["output_bundles"]["current_task"]["outputs"]
    assert payload["output_bundles"]["analysis_print_bundle"]["settings"]


def test_dashboard_service_preview_cp2k_spec_task_supports_nose_thermostat(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="aimd_nvt_gamma",
        task_intent=None,
        parameter_overrides={"THERMOSTAT_TYPE": "NOSE", "THERMO_TIMECON_FS": "150"},
        queue=None,
        job_name="sic-aimd",
        ppn=None,
        walltime=None,
        project_name="sic-aimd",
    )

    assert payload["parameter_values"]["THERMOSTAT_TYPE"] == "NOSE"
    assert "TYPE NOSE" in payload["rendered_input"]
    assert "&NOSE" in payload["rendered_input"]
    assert "TIMECON [fs] 150.0" in payload["rendered_input"]


def test_dashboard_service_preview_cp2k_spec_task_supports_nve_task(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="aimd_nve_gamma",
        task_intent=None,
        parameter_overrides=None,
        queue=None,
        job_name="sic-nve",
        ppn=None,
        walltime=None,
        project_name="sic-nve",
    )

    assert payload["task_id"] == "aimd_nve_gamma"
    assert "ENSEMBLE NVE" in payload["rendered_input"]
    assert "&THERMOSTAT" not in payload["rendered_input"]


def test_dashboard_service_preview_cp2k_spec_task_supports_ot_minimizer_override(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]

    payload = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="geo_opt_periodic_gamma_ot",
        task_intent=None,
        parameter_overrides={"OT_MINIMIZER": "CG"},
        queue=None,
        job_name="sic-geo",
        ppn=None,
        walltime=None,
        project_name="sic-geo",
    )

    assert payload["parameter_values"]["OT_MINIMIZER"] == "CG"
    assert "MINIMIZER CG" in payload["rendered_input"]


def test_dashboard_service_submit_cp2k_spec_task_uses_confirmed_input_override(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]
    preview = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="geo_opt_periodic_gamma_ot",
        queue=None,
        job_name="sic-geoopt",
        ppn=None,
        walltime=None,
        project_name="sic-geoopt",
    )
    edited_input = preview["rendered_input"] + "\n! confirmed edit\n"
    captured: dict[str, str | None] = {}
    original_prepare_run_dir = service._cp2k_launch.prepare_run_dir

    def wrapped_prepare_run_dir(*args, **kwargs):
        captured["rendered_input_text"] = kwargs.get("rendered_input_text")
        return original_prepare_run_dir(*args, **kwargs)

    service._cp2k_launch.prepare_run_dir = wrapped_prepare_run_dir

    payload = service.submit_cp2k_spec_task(
        "zstu_grjin",
        task_id="geo_opt_periodic_gamma_ot",
        context_text=preview["context_text"],
        input_text=edited_input,
        queue=None,
        job_name="sic-geoopt",
        task_profile="cp2k",
        ppn=None,
        walltime=None,
        project_name="sic-geoopt",
    )

    assert payload["run_id"]
    assert str(captured["rendered_input_text"]).endswith("! confirmed edit\n")
    [run] = service.automation.repo.list_runs()
    assert Path(run.run_dir).parent == tmp_path / "runs"


def test_dashboard_service_export_cp2k_spec_task_local_writes_input_and_context(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    service._cp2k_local_export_root = tmp_path / "local-exports"
    uploads = [
        {"filename": "case/SiC.cif", "file": _bytes_file(_cif_bytes())},
    ]
    preview = service.preview_cp2k_spec_task(
        "zstu_grjin",
        uploads,
        task_id="geo_opt_periodic_gamma_ot",
        queue=None,
        job_name="sic-local",
        ppn=None,
        walltime=None,
        project_name="sic-local",
    )

    payload = service.export_cp2k_spec_task_local(
        "zstu_grjin",
        task_id=preview["task_id"],
        context_text=preview["context_text"],
        input_text=preview["rendered_input"],
        open_dir=False,
    )

    input_path = Path(payload["input_path"])
    context_path = Path(payload["context_path"])
    assert input_path.exists()
    assert context_path.exists()
    assert "PROJECT sic-local" in input_path.read_text(encoding="utf-8")
    assert "PERIODIC XYZ #Direction(s) of applied PBC (geometry aspect)" in input_path.read_text(encoding="utf-8")
    assert context_path.read_text(encoding="utf-8") == preview["context_text"]
    assert Path(payload["local_dir"]).parent == service._cp2k_local_export_root


def test_dashboard_service_export_cp2k_spec_task_local_renders_analysis_bundle_from_policy_output(tmp_path: Path) -> None:
    service, _broker = _automation_dashboard_service(tmp_path)
    service._cp2k_local_export_root = tmp_path / "local-exports"
    context_text = (ROOT / "tests" / "fixtures" / "cp2k" / "render_contexts" / "band_structure_kpath.yaml").read_text(encoding="utf-8")

    payload = service.export_cp2k_spec_task_local(
        "zstu_grjin",
        task_id="band_structure_kpath",
        context_text=context_text,
        input_text=None,
        open_dir=False,
    )

    input_path = Path(payload["input_path"])
    rendered = input_path.read_text(encoding="utf-8")

    assert "&BAND_STRUCTURE ON" in rendered
    assert "ADDED_MOS 12" in rendered


def test_dashboard_mobile_route_returns_mobile_bootstrap(tmp_path: Path) -> None:
    service = _dashboard_service_with_temp_repo(FakeBroker(_config()), tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/mobile?target=alpha&tab=runs")
        response = conn.getresponse()
        payload = response.read().decode("utf-8")
        assert response.status == 200
        assert "window.__AUTOSIMLAB_MOBILE_MODE = true;" in payload
        assert 'id="mobileRunsButton"' in payload
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _bytes_file(payload: bytes):
    import io

    return io.BytesIO(payload)


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _cif_bytes(*, periodic: bool = True) -> bytes:
    import io

    from ase import Atoms
    from ase.io import write as ase_write

    buffer = io.BytesIO()
    atoms = Atoms(
        "SiC",
        positions=[(0.0, 0.0, 0.0), (1.09, 1.09, 1.09)],
        cell=[4.36, 4.36, 4.36] if periodic else None,
        pbc=periodic,
    )
    ase_write(buffer, atoms, format="cif")
    return buffer.getvalue()


def _poscar_bytes() -> bytes:
    import io

    from ase import Atoms
    from ase.io import write as ase_write

    buffer = io.StringIO()
    atoms = Atoms(
        "SiC",
        positions=[(0.0, 0.0, 0.0), (1.09, 1.09, 1.09)],
        cell=[4.36, 4.36, 4.36],
        pbc=True,
    )
    ase_write(buffer, atoms, format="vasp")
    return buffer.getvalue().encode("utf-8")


def _multipart_payload(*, fields: dict[str, str], files: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    boundary = "----autosimlab-test-boundary"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        chunks.append(value.encode("utf-8"))
        chunks.append(b"\r\n")
    for field_name, filename, data in files:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            (
                f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(data)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def test_dashboard_get_runs_includes_task_group_metadata(tmp_path: Path) -> None:
    service, broker = _automation_dashboard_service(tmp_path)
    broker.runner.job_state = "R"
    imported = service.import_remote_run(
        software="cp2k",
        target="zstu_grjin",
        job_id="12345.node200",
        remote_dir="~/autosimlab-runs/zstu_grjin/20260314-120000-sic",
        input_file="SiC.inp",
    )

    payload = service.list_runs()

    assert payload["runs"][0]["run_id"] == imported["run"]["run_id"]
    assert payload["runs"][0]["project_id"]
    assert payload["runs"][0]["project_name"] == "20260314-120000-sic"
    assert payload["runs"][0]["project_source"] == "remote:~/autosimlab-runs/zstu_grjin/20260314-120000-sic"
    assert payload["runs"][0]["task_group_id"]
    assert payload["runs"][0]["task_group_label"] == payload["runs"][0]["job_name"]
    assert payload["runs"][0]["task_group_source"] == "~/autosimlab-runs/zstu_grjin/20260314-120000-sic"
    assert payload["runs"][0]["is_imported"] is True
    assert payload["local_data_dir"] == str(tmp_path)
    assert payload["local_runs_db"] == str(tmp_path / "runs.sqlite3")


def test_dashboard_service_reuses_project_id_across_targets(tmp_path: Path) -> None:
    config = AppConfig(
        profiles={"hillstone": Profile(name="hillstone", kind="vpn", backend="gui_app")},
        targets={
            "zstu_grjin": Target(
                name="zstu_grjin",
                kind="hpc",
                vpn_profile="hillstone",
                scheduler="pbs",
                submit_root="~/autosimlab-runs/zstu_grjin",
                ssh_alias="zstu",
                submit_command="qsub",
                task_profiles={"default": "any", "cp2k": "cpu_fullnode_flexible"},
            ),
            "gengzi": Target(
                name="gengzi",
                kind="hpc",
                vpn_profile="hillstone",
                scheduler="slurm",
                submit_root="~/autosimlab-runs/gengzi",
                ssh_alias="gengzi",
                submit_command="sbatch",
                task_profiles={"default": "any", "cp2k": "cpu_fullnode_flexible"},
            ),
        },
    )
    service = _dashboard_service_with_temp_repo(FakeBroker(config), tmp_path)
    first_input = _write_cp2k_input_dir(tmp_path, "sic-nvt-300k")
    second_input = _write_cp2k_input_dir(tmp_path, "sic-nvt-500k")

    first = service.automation.create_run(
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
    second = service.automation.create_run(
        RunSpec(
            software="cp2k",
            target="gengzi",
            input_dir=str(second_input),
            task_profile="cp2k",
            job_name="sic-nvt-500k",
            project_name="nengliang",
            project_source="upload/nengliang",
            input_source="upload/sic-nvt-500k",
        )
    )

    runs = {item["run_id"]: item for item in service.list_runs()["runs"]}
    assert runs[first.run_id]["project_id"] == runs[second.run_id]["project_id"]
    assert runs[first.run_id]["project_name"] == "nengliang"
    assert runs[second.run_id]["project_name"] == "nengliang"
    assert {runs[first.run_id]["target"], runs[second.run_id]["target"]} == {"zstu_grjin", "gengzi"}
    filtered = service.list_runs(target_name="gengzi")["runs"]
    assert [item["run_id"] for item in filtered] == [second.run_id]


def test_dashboard_service_submit_task_batches_subdirectories_into_one_project(tmp_path: Path) -> None:
    service, _ = _automation_dashboard_service(tmp_path)
    uploads = [
        {"filename": "nengliang/README.md", "file": _bytes_file(b"batch root note\n")},
        {"filename": "nengliang/.DS_Store", "file": _bytes_file(b"ignored\n")},
        {"filename": "nengliang/sic-nvt-300k/SiC.inp", "file": _bytes_file(b"&GLOBAL\n&MOTION\n&MD\nSTEPS 10\n&END MD\n&END MOTION\n")},
        {"filename": "nengliang/sic-nvt-500k/SiC.inp", "file": _bytes_file(b"&GLOBAL\n&MOTION\n&MD\nSTEPS 10\n&END MD\n&END MOTION\n")},
        {"filename": "nengliang/bad-case/README.txt", "file": _bytes_file(b"missing cp2k inputs\n")},
    ]

    payload = service.submit_task(
        "zstu_grjin",
        uploads,
        mode="generated",
        software="cp2k",
        queue="sugon",
        task_profile="cp2k",
        input_file="SiC.inp",
        project_name="nengliang",
        batch_mode="subdirectories",
    )

    assert payload["batch_mode"] == "subdirectories"
    assert payload["project_name"] == "nengliang"
    assert payload["submitted_count"] == 2
    assert {item["attempt_name"] for item in payload["submitted"]} == {"sic-nvt-300k", "sic-nvt-500k"}
    assert {item["project_id"] for item in payload["submitted"]} == {payload["project_id"]}
    assert payload["skipped"]
    assert payload["skipped"][0]["name"] == "bad-case"

    runs = service.automation.list_runs()
    assert {item["job_name"] for item in runs} == {"sic-nvt-300k", "sic-nvt-500k"}
    assert {item["project_id"] for item in runs} == {payload["project_id"]}


def test_dashboard_open_local_runs_data_dir_endpoint_opens_folder(tmp_path: Path, monkeypatch) -> None:
    service, _ = _automation_dashboard_service(tmp_path)
    opened: list[str] = []

    monkeypatch.setattr(dashboard_module, "_open_in_file_manager", lambda path: opened.append(str(path)))

    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/runs/open-local-data",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["ok"] is True
        assert payload["local_data_dir"] == str(tmp_path)
        assert opened == [str(tmp_path)]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_post_import_remote_endpoint_returns_409_with_existing_run(tmp_path: Path) -> None:
    service, broker = _automation_dashboard_service(tmp_path)
    broker.runner.job_state = "R"
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    body = json.dumps(
        {
            "software": "cp2k",
            "target": "zstu_grjin",
            "job_id": "12345.node200",
            "remote_dir": "~/autosimlab-runs/zstu_grjin/20260314-120000-sic",
            "input_file": "SiC.inp",
        }
    ).encode("utf-8")
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("POST", "/api/runs/import-remote", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        first_run_id = payload["run"]["run_id"]

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("POST", "/api/runs/import-remote", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 409
        assert payload["run"]["run_id"] == first_run_id
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_post_cancel_endpoint_cancels_remote_job(tmp_path: Path) -> None:
    service, broker = _automation_dashboard_service(tmp_path)
    broker.runner.job_state = "R"
    imported = service.import_remote_run(
        software="cp2k",
        target="zstu_grjin",
        job_id="12345.node200",
        remote_dir="~/autosimlab-runs/zstu_grjin/20260314-120000-sic",
        input_file="SiC.inp",
    )
    run_id = imported["run"]["run_id"]
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            f"/api/runs/{run_id}/cancel",
            body=json.dumps({}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["status"] == "cancelled"
        assert broker.runner.cancelled_job_ids == ["12345.node200"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_post_delete_run_endpoint_removes_one_run(tmp_path: Path) -> None:
    service, _ = _automation_dashboard_service(tmp_path)
    input_dir = _write_cp2k_input_dir(tmp_path, "delete-one")
    run = service.automation.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
            job_name="delete-one",
        )
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            f"/api/runs/{run.run_id}/delete",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["deleted_run_ids"] == [run.run_id]
        assert service.automation.list_runs() == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_post_attempt_delete_and_restore_endpoints_only_touch_selected_attempt(tmp_path: Path) -> None:
    service, _ = _automation_dashboard_service(tmp_path)
    input_dir = _write_cp2k_input_dir(tmp_path, "delete-attempt")
    run = service.automation.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
            job_name="delete-attempt",
        )
    )
    second_layout = automation_module._ensure_attempt_layout(run.run_dir, 1)
    automation_module._upsert_attempt_entry(
        run.manifest,
        run.run_dir,
        0,
        updates={"status": "completed", "job_id": "job-0", "remote_dir": "/remote/0"},
    )
    automation_module._upsert_attempt_entry(
        run.manifest,
        run.run_dir,
        1,
        updates={
            "status": "stalled",
            "action": "retry",
            "source_attempt_index": 0,
            "job_id": "job-1",
            "remote_dir": "/remote/1",
        },
    )
    run.manifest["current_attempt_index"] = 1
    run.inputs_dir = str(second_layout["inputs_dir"])
    run.submit_dir = str(second_layout["submit_dir"])
    run.raw_results_dir = str(second_layout["raw_results_dir"])
    run.parsed_dir = str(second_layout["parsed_dir"])
    run.figures_dir = str(second_layout["figures_dir"])
    run.report_dir = str(second_layout["report_dir"])
    run.job_id = "job-1"
    run.remote_dir = "/remote/1"
    run.status = "stalled"
    service.automation.repo.update_run(run)

    first_attempt_dir = Path(run.run_dir) / "attempts" / "0000"
    second_attempt_dir = Path(run.run_dir) / "attempts" / "0001"
    assert first_attempt_dir.exists()
    assert second_attempt_dir.exists()

    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            f"/api/runs/{run.run_id}/attempt-delete",
            body=json.dumps({"attempt_index": 0}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["deleted_attempt_index"] == 0
        assert len(service.automation.list_runs()) == 1
        assert not first_attempt_dir.exists()
        assert second_attempt_dir.exists()

        conn.request(
            "POST",
            f"/api/runs/{run.run_id}/attempt-restore",
            body=json.dumps({"attempt_index": 0}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["restored_attempt_index"] == 0
        assert first_attempt_dir.exists()
        assert len(service.automation.list_runs()) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_post_delete_run_group_endpoint_removes_group(tmp_path: Path) -> None:
    service, _ = _automation_dashboard_service(tmp_path)
    input_dir = _write_cp2k_input_dir(tmp_path, "delete-group")
    first = service.automation.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
            job_name="delete-group",
        )
    )
    second = service.automation.create_run(
        RunSpec(
            software="cp2k",
            target="zstu_grjin",
            input_dir=str(input_dir),
            task_profile="cp2k",
            job_name="delete-group",
        )
    )
    group_id = next(item["task_group_id"] for item in service.automation.list_runs() if item["run_id"] == first.run_id)
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/run-groups/delete",
            body=json.dumps({"group_id": group_id}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert set(payload["deleted_run_ids"]) == {first.run_id, second.run_id}
        assert payload["deleted_group_id"] == group_id
        assert service.automation.list_runs() == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class FakeAutomation:
    def list_runs(self, *, target=None):
        runs = [
            {
                "run_id": "run-1",
                "status": "queued",
                "software": "cp2k",
                "target": "alpha",
                "job_name": "sic",
                "queue": "cpu",
            },
            {
                "run_id": "run-2",
                "status": "running",
                "software": "cp2k",
                "target": "beta",
                "job_name": "diamond",
                "queue": "gpu",
            }
        ]
        if target:
            return [item for item in runs if item["target"] == target]
        return runs

    def serialize_run(self, run):
        from dataclasses import asdict

        payload = asdict(run)
        manifest = payload.get("manifest") or {}
        payload["current_retry_reason"] = manifest.get("current_retry_reason")
        payload["current_retry_action_type"] = manifest.get("current_retry_action_type")
        payload["current_attempt_index"] = manifest.get("current_attempt_index", 0)
        payload["attempts"] = list(manifest.get("attempts") or [])
        return payload

    def get_run_detail(self, run_id: str, attempt_index: int | None = None):
        return {
            "run": {"run_id": run_id, "status": "queued", "software": "cp2k", "target": "alpha", "job_name": "sic", "queue": "cpu", "ppn": 64, "job_id": "123", "analysis": {}, "current_attempt_index": attempt_index or 0},
            "approvals": [{"approval_id": 1, "action": "submit", "status": "pending", "created_at": "2026-03-14T00:00:00+00:00"}],
            "live_monitor": {
                "scheduler_state": "running",
                "health_state": "watch",
                "recommendation": "continue_watch",
                "reasons": ["Recent ionic steps contain repeated SCF convergence warnings."],
                "ensemble": "nvt",
                "temperature_target_k": 300.0,
                "temperature_current_k": 325.0,
                "estimated_total_runtime_seconds": 7200.0,
                "estimated_core_hours": 128.0,
                "current_step": 3,
                "target_steps": 10,
            },
            "step_metrics": [{"metric_id": 1, "step_index": 3, "duration_seconds": 60.0, "step_energy": -10.0, "step_temperature": 300.0, "observed_at": "2026-03-14T00:00:00+00:00"}],
        }

    def approve(self, run_id: str, *, action: str, note: str | None = None, attempt_index: int | None = None):
        from autosimlab.automation import RunRecord

        return RunRecord(
            run_id=run_id,
            software="cp2k",
            target="alpha",
            scheduler="slurm",
            task_profile="cp2k",
            analysis_recipe="default",
            report_mode="markdown",
            status="queued",
            job_name="sic",
            account="default",
            input_dir="/tmp/in",
            run_dir="/tmp/run",
            inputs_dir="/tmp/run/inputs",
            submit_dir="/tmp/run/submit",
            raw_results_dir="/tmp/run/raw",
            parsed_dir="/tmp/run/parsed",
            figures_dir="/tmp/run/figures",
            report_dir="/tmp/run/report",
            queue="cpu",
            ppn=64,
            created_at="2026-03-14T00:00:00+00:00",
            updated_at="2026-03-14T00:00:00+00:00",
        )

    def cancel(self, run_id: str, *, note: str | None = None):
        record = self.approve(run_id, action="submit", note=note)
        record.status = "cancelled"
        return record

    def request_retry(
        self,
        run_id: str,
        *,
        attempt_index: int | None = None,
        note: str | None = None,
        queue: str | None = None,
        ppn: int | None = None,
        walltime: str | None = None,
        retry_action_type: str | None = None,
        selected_restart_file: str | None = None,
        selected_resume_step: int | None = None,
        selected_wfn_file: str | None = None,
        edited_input_text: str | None = None,
    ):
        record = self.approve(run_id, action="retry", note=note)
        record.status = "awaiting_retry_approval"
        record.queue = queue or record.queue
        record.ppn = ppn or record.ppn
        record.walltime = walltime or "48:00:00"
        record.manifest = {
            "current_attempt_index": attempt_index or 0,
            "current_retry_reason": "walltime_exhausted",
            "current_retry_action_type": "resume_exact",
            "attempts": [
                {
                    "attempt_index": attempt_index or 0,
                    "retry_reason": "walltime_exhausted",
                    "retry_action_type": retry_action_type or "resume_exact",
                    "stitch_capability": "strict_stitch",
                    "selected_restart_file": selected_restart_file,
                    "selected_resume_step": selected_resume_step,
                    "selected_wfn_file": selected_wfn_file,
                    "manual_input_override": bool(edited_input_text),
                }
            ],
        }
        return record

    def preview_retry_request(
        self,
        run_id: str,
        *,
        attempt_index: int | None = None,
        queue: str | None = None,
        ppn: int | None = None,
        walltime: str | None = None,
        retry_action_type: str | None = None,
        selected_restart_file: str | None = None,
        selected_resume_step: int | None = None,
        selected_wfn_file: str | None = None,
        rebuild_input: bool = False,
    ):
        return {
            "run_id": run_id,
            "source_attempt_index": attempt_index or 0,
            "software": "cp2k",
            "queue": queue or "cpu",
            "ppn": ppn or 64,
            "walltime": walltime or "48:00:00",
            "retry_reason": "walltime_exhausted",
            "retry_policy": "direct_retry",
            "retry_action_type": retry_action_type or "resume_exact",
            "candidate_restart_files": ["sic.restart"],
            "candidate_restart_points": [
                {"name": "sic.restart", "kind": "main_restart", "step": None, "sequence": None, "label": "sic.restart (latest main restart)"},
                {"name": "sic-restart-history-1.restart", "kind": "history_backup", "step": 10, "sequence": 1, "label": "sic-restart-history-1.restart (backup step 10)"},
            ],
            "candidate_wfn_files": ["sic.wfn"],
            "selected_restart_file": selected_restart_file or "sic.restart",
            "selected_resume_step": selected_resume_step,
            "selected_wfn_file": selected_wfn_file or "sic.wfn",
            "resume_files": ["sic.restart", "sic.wfn"],
            "resume_notes": ["Using CP2K restart state for exact resume."],
            "input_text": "&GLOBAL\n  PROJECT sic\n&END GLOBAL\n",
            "user_message": "preview",
        }

    def withdraw_retry_request(self, run_id: str, *, note: str | None = None, attempt_index: int | None = None):
        record = self.approve(run_id, action="retry", note=note)
        record.status = "completed"
        record.manifest = {
            "current_attempt_index": 0,
            "current_retry_reason": None,
            "current_retry_action_type": None,
            "attempts": [{"attempt_index": 0}],
        }
        return record

    def analyze_run(self, run_id: str, *, attempt_index: int | None = None):
        record = self.approve(run_id, action="submit")
        record.status = "completed"
        record.analysis = {
            "summary_path": "/tmp/run/report/summary.json",
            "table_paths": {"bands": "/tmp/run/parsed/bands.csv"},
            "plot_paths": {"band_structure": "/tmp/run/figures/band.png"},
            "summary": {"summary_metrics": {"band_gap_ev": 0.3}},
        }
        return record

    def delete_run_attempt(self, run_id: str, *, attempt_index: int):
        return {
            "run": {"run_id": run_id, "current_attempt_index": max(0, attempt_index - 1), "attempts": [], "deleted_attempts": [{"attempt_index": attempt_index}]},
            "deleted_attempt_index": attempt_index,
            "current_attempt_index": max(0, attempt_index - 1),
        }

    def restore_run_attempt(self, run_id: str, *, attempt_index: int):
        return {
            "run": {"run_id": run_id, "current_attempt_index": attempt_index, "attempts": [{"attempt_index": attempt_index}], "deleted_attempts": []},
            "restored_attempt_index": attempt_index,
            "current_attempt_index": attempt_index,
        }


class RefreshAwareAutomation(FakeAutomation):
    def __init__(self) -> None:
        self.refresh_calls: list[tuple[str | None, str | None]] = []

    def refresh_runs(self, run_id: str | None = None, *, target_name: str | None = None):
        self.refresh_calls.append((run_id, target_name))
        return {"polled": [], "monitored": []}

def test_dashboard_run_endpoints_return_payloads() -> None:
    service = DashboardService(FakeBroker(_config()))
    service.automation = FakeAutomation()
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["runs"][0]["run_id"] == "run-1"

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs?target=beta")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert [item["run_id"] for item in payload["runs"]] == ["run-2"]

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs/run-1")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["run_id"] == "run-1"
        assert payload["live_monitor"]["recommendation"] == "continue_watch"
        assert payload["live_monitor"]["reasons"] == ["Recent ionic steps contain repeated SCF convergence warnings."]
        assert payload["live_monitor"]["ensemble"] == "nvt"

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/runs/run-1/approve",
            body=json.dumps({"action": "submit"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["status"] == "queued"

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/runs/run-1/cancel",
            body=json.dumps({}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["status"] == "cancelled"

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/runs/run-1/retry",
            body=json.dumps({"attempt_index": 2, "queue": "gpu", "ppn": 32, "walltime": "48:00:00", "selected_resume_step": 10}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["status"] == "awaiting_retry_approval"
        assert payload["run"]["queue"] == "gpu"
        assert payload["run"]["current_attempt_index"] == 2
        assert payload["run"]["current_retry_reason"] == "walltime_exhausted"
        assert payload["run"]["current_attempt"]["selected_resume_step"] == 10

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/runs/run-1/retry-preview",
            body=json.dumps({"attempt_index": 2, "retry_action_type": "resume_exact", "selected_resume_step": 10}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["source_attempt_index"] == 2
        assert payload["retry_action_type"] == "resume_exact"
        assert payload["selected_resume_step"] == 10
        assert "input_text" in payload

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/runs/run-1/retry-withdraw",
            body=json.dumps({}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["status"] == "completed"

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request(
            "POST",
            "/api/runs/run-1/analyze",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["analysis"]["summary_path"].endswith("summary.json")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_analysis_file_endpoint_serves_summary_and_plot(tmp_path: Path) -> None:
    summary_path = tmp_path / "summary.json"
    summary_path.write_text('{"ok":true}\n', encoding="utf-8")
    plot_path = tmp_path / "band.png"
    plot_path.write_bytes(b"\x89PNG\r\n\x1a\n")

    class FileAutomation(FakeAutomation):
        def get_run_detail(self, run_id: str):
            payload = super().get_run_detail(run_id)
            payload["run"]["run_dir"] = str(tmp_path)
            payload["run"]["analysis"] = {
                "summary_path": str(summary_path),
                "table_paths": {},
                "plot_paths": {"band_structure": str(plot_path)},
                "summary": {"summary_metrics": {"band_gap_ev": 0.3}},
            }
            return payload

    service = DashboardService(FakeBroker(_config()))
    service.automation = FileAutomation()
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs/run-1/analysis-file?kind=summary")
        response = conn.getresponse()
        body = response.read()
        assert response.status == 200
        assert response.getheader("Content-Type", "").startswith("application/json")
        assert body == b'{"ok":true}\n'

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs/run-1/analysis-file?kind=plot&name=band_structure")
        response = conn.getresponse()
        body = response.read()
        assert response.status == 200
        assert response.getheader("Content-Type", "").startswith("image/png")
        assert body == b"\x89PNG\r\n\x1a\n"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_refresh_query_controls_target_and_run_refresh() -> None:
    broker = FakeBroker(_config())
    ensure_calls = 0
    snapshot_calls = 0
    original_ensure = broker.ensure
    original_snapshot = broker.scheduler_snapshot

    def counted_ensure(target_name: str):
        nonlocal ensure_calls
        ensure_calls += 1
        return original_ensure(target_name)

    def counted_snapshot(target_name: str, *, account: str = "default", timeout: float = 30.0):
        nonlocal snapshot_calls
        snapshot_calls += 1
        return original_snapshot(target_name, account=account, timeout=timeout)

    broker.ensure = counted_ensure
    broker.scheduler_snapshot = counted_snapshot
    service = DashboardService(broker)

    def schedule_pending_refresh(target_name: str) -> bool:
        service._target_payload_refreshing.add(target_name)
        return True

    service._schedule_target_payload_refresh = schedule_pending_refresh
    automation = RefreshAwareAutomation()
    service.automation = automation
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/targets/alpha/snapshot")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["snapshot_meta"]["cached"] is False
        assert payload["snapshot_meta"]["pending"] is True
        assert ensure_calls == 0
        assert snapshot_calls == 0

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/targets/alpha/snapshot?refresh=1")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["snapshot_meta"]["cached"] is False
        assert payload["snapshot_meta"]["pending"] is False
        assert ensure_calls == 1
        assert snapshot_calls == 1

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/targets/alpha/snapshot")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["snapshot_meta"]["cached"] is True
        assert payload["snapshot_meta"]["pending"] is False

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["runs"][0]["run_id"] == "run-1"
        assert automation.refresh_calls == []

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs?refresh=1")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["runs"][0]["run_id"] == "run-1"
        assert automation.refresh_calls == [(None, None)]

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs?target=beta&refresh=1")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert [item["run_id"] for item in payload["runs"]] == ["run-2"]
        assert automation.refresh_calls == [(None, None), (None, "beta")]

        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/runs/run-1?refresh=1")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["run"]["run_id"] == "run-1"
        assert automation.refresh_calls == [(None, None), (None, "beta"), ("run-1", None)]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_dashboard_internal_errors_are_printed_to_terminal(capsys) -> None:
    service = DashboardService(FakeBroker(_config()))

    def boom(*args, **kwargs):
        raise RuntimeError("snapshot exploded")

    service.target_payload = boom
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_dashboard_handler(service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/api/targets/alpha/snapshot")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 500
        assert payload["error"] == "snapshot exploded"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    captured = capsys.readouterr()
    assert "GET /api/targets/alpha/snapshot" in captured.err
    assert "RuntimeError: snapshot exploded" in captured.err
