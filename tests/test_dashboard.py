import http.client
import json
import threading
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from autosimlab.dashboard import DashboardService, DashboardSessionController, create_dashboard_handler
from autosimlab.models import AppConfig, EnsureResult, Profile, SubmissionResult, Target
from autosimlab.scheduler import QueueInfo, QueueRecommendation, SchedulerSnapshot


class FakeBroker:
    def __init__(self, config: AppConfig, *, ensure_ok: bool = True) -> None:
        self.config = config
        self.ensure_ok = ensure_ok
        self.submissions: list[tuple[str, str | None, str | None, str]] = []

    def ensure(self, target_name: str):
        return EnsureResult(
            ok=self.ensure_ok,
            target=target_name,
            profile=self.config.target(target_name).vpn_profile,
            actions=["checked"],
            message=None if self.ensure_ok else "VPN unavailable",
        )

    def scheduler_snapshot(self, target_name: str):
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


def _config() -> AppConfig:
    return AppConfig(
        profiles={
            "clash": Profile(name="clash", kind="clash", backend="clash_api"),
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


def test_dashboard_service_lists_only_hpc_targets() -> None:
    service = DashboardService(FakeBroker(_config()))
    targets = service.list_targets()
    assert len(targets) == 1
    assert targets[0]["name"] == "alpha"
    assert targets[0]["scheduler"] == "slurm"


def test_dashboard_service_payload_contains_submission_context() -> None:
    service = DashboardService(FakeBroker(_config()))
    payload = service.target_payload("alpha")
    assert payload["ensure"]["ok"] is True
    assert payload["resources"]["scheduler"] == "slurm"
    assert payload["submission_context"]["recommended_now"]["queue"] == "cpu"
    assert payload["submission_context"]["fallback_when_full"]["queue"] == "cpu"
    profiles = {item["name"]: item for item in payload["submission_context"]["task_profiles"]}
    assert profiles["cp2k"]["recommended_now"]["queue"] == "cpu"
    assert profiles["cp2k"]["recommended_ppn"] == 64
    assert profiles["gpumd"]["recommended_now"]["queue"] == "gpu"


def test_dashboard_service_returns_no_resources_when_ensure_fails() -> None:
    service = DashboardService(FakeBroker(_config(), ensure_ok=False))
    payload = service.target_payload("alpha")
    assert payload["ensure"]["ok"] is False
    assert payload["resources"] is None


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


def test_dashboard_service_exposes_generated_templates_for_zstu_targets() -> None:
    config = AppConfig(
        profiles={
            "clash": Profile(name="clash", kind="clash", backend="clash_api"),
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
    payload = service.target_payload("zstu_grjin")
    softwares = {item["software"] for item in payload["generated_templates"]}
    assert softwares == {"cp2k", "vasp"}
    generated = {item["software"]: item for item in payload["generated_templates"]}
    assert generated["cp2k"]["recommended_queue"] == "sugon"
    assert generated["cp2k"]["recommended_ppn"] == 64


def test_dashboard_service_submit_generated_task_builds_script_and_submits() -> None:
    config = AppConfig(
        profiles={
            "clash": Profile(name="clash", kind="clash", backend="clash_api"),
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
    service = DashboardService(broker)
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


def test_dashboard_service_submit_task_auto_generates_when_script_missing() -> None:
    config = AppConfig(
        profiles={
            "clash": Profile(name="clash", kind="clash", backend="clash_api"),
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
    service = DashboardService(broker)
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


def test_dashboard_post_submit_task_endpoint_supports_generated_mode() -> None:
    config = AppConfig(
        profiles={
            "clash": Profile(name="clash", kind="clash", backend="clash_api"),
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
    service = DashboardService(broker)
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


def _bytes_file(payload: bytes):
    import io

    return io.BytesIO(payload)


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


class FakeAutomation:
    def list_runs(self):
        return [
            {
                "run_id": "run-1",
                "status": "queued",
                "software": "cp2k",
                "target": "alpha",
                "job_name": "sic",
                "queue": "cpu",
            }
        ]

    def get_run_detail(self, run_id: str):
        return {
            "run": {"run_id": run_id, "status": "queued", "software": "cp2k", "target": "alpha", "job_name": "sic", "queue": "cpu", "ppn": 64, "job_id": "123"},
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

    def approve(self, run_id: str, *, action: str, note: str | None = None):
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
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
