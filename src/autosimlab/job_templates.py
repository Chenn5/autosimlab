from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
import re

from .models import Target
from .scheduler import SchedulerSnapshot, task_profile_recommendation


@dataclass(frozen=True)
class TemplateSpec:
    software: str
    scheduler: str
    default_ppn: int
    task_profile: str
    required_files: tuple[str, ...]
    input_extensions: tuple[str, ...]
    executable_label: str
    notes: str
    default_walltime: str | None = None
    software_family: str | None = None
    default_executable_name: str | None = None
    gamma_only_executable_name: str | None = None
    slurm_launcher: str | None = None


TEMPLATE_SPECS: dict[str, dict[str, TemplateSpec]] = {
    "zstu_grjin": {
        "cp2k": TemplateSpec(
            software="cp2k",
            scheduler="pbs",
            default_ppn=64,
            task_profile="cp2k",
            required_files=(),
            input_extensions=(".inp",),
            executable_label="cp2k.psmp",
            notes="生成 PBS 脚本并使用 grjin 的 CP2K 2026.1 环境。",
            software_family="cp2k",
            default_executable_name="cp2k.psmp",
        ),
        "vasp": TemplateSpec(
            software="vasp",
            scheduler="pbs",
            default_ppn=32,
            task_profile="vasp",
            required_files=("INCAR", "KPOINTS", "POSCAR", "POTCAR"),
            input_extensions=(),
            executable_label="vasp_std / vasp_gam",
            notes="生成 PBS 脚本并使用 grjin 的 VASP 6.5.1 环境。Gamma-only 1x1x1 KPOINTS 会自动切换到 vasp_gam。",
            software_family="vasp",
            default_executable_name="vasp_std",
            gamma_only_executable_name="vasp_gam",
        ),
    },
    "zstu_zqjiang": {
        "cp2k": TemplateSpec(
            software="cp2k",
            scheduler="pbs",
            default_ppn=64,
            task_profile="cp2k",
            required_files=(),
            input_extensions=(".inp",),
            executable_label="cp2k.psmp",
            notes="生成 PBS 脚本并使用 zqjiang 的 CP2K 2026.1 环境。",
            software_family="cp2k",
            default_executable_name="cp2k.psmp",
        ),
    },
    "gengzi": {
        "cp2k": TemplateSpec(
            software="cp2k",
            scheduler="slurm",
            default_ppn=64,
            task_profile="cp2k",
            required_files=(),
            input_extensions=(".inp",),
            executable_label="cp2k.psmp",
            notes="生成 Slurm 脚本并加载 gengzi 上的 CP2K/2024.3-intel 模块环境。经真实提交验证，使用 mpirun 启动。",
            software_family="cp2k",
            default_executable_name="cp2k.psmp",
            slurm_launcher="mpirun",
        ),
    },
}


def supported_templates(target_name: str) -> list[str]:
    return sorted(TEMPLATE_SPECS.get(target_name, {}).keys())


def recommend_software_template(target_name: str, local_dir: Path) -> dict[str, Any] | None:
    specs = TEMPLATE_SPECS.get(target_name, {})
    if not specs:
        return None
    relative_files = sorted(
        str(path.relative_to(local_dir)).replace("\\", "/")
        for path in local_dir.rglob("*")
        if path.is_file()
    )
    if not relative_files:
        return None
    lowered_paths = [path.lower() for path in relative_files]
    basenames = {PurePosixPath(path).name.lower() for path in relative_files}
    candidates: list[dict[str, Any]] = []
    for software, spec in sorted(specs.items()):
        matched_required = [
            name
            for name in spec.required_files
            if name.lower() in basenames or name.lower() in lowered_paths
        ]
        matched_inputs = [
            path
            for path in relative_files
            if any(path.lower().endswith(ext.lower()) for ext in spec.input_extensions)
        ]
        score = 0
        confidence = ""
        reason = ""
        if spec.required_files and len(matched_required) == len(spec.required_files):
            score = 1000 + len(matched_required) * 20 + min(len(matched_inputs), 9)
            confidence = "high"
            reason = f"Matched required files: {', '.join(matched_required)}."
        elif spec.required_files and matched_required:
            score = 100 + len(matched_required) * 20 + min(len(matched_inputs), 9)
            confidence = "medium"
            reason = f"Matched some required files: {', '.join(matched_required)}."
        elif matched_inputs:
            score = 300 + min(len(matched_inputs), 99)
            confidence = "medium"
            reason = f"Found matching input files: {', '.join(matched_inputs[:3])}."
        if score <= 0:
            continue
        candidates.append(
            {
                "software": software,
                "score": score,
                "confidence": confidence,
                "reason": reason,
                "matched_required_files": matched_required,
                "matched_input_files": matched_inputs,
            }
        )
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (
            -int(item["score"]),
            -len(item["matched_required_files"]),
            -len(item["matched_input_files"]),
            str(item["software"]),
        )
    )
    top = candidates[0]
    tied = [
        item
        for item in candidates
        if int(item["score"]) == int(top["score"])
        and len(item["matched_required_files"]) == len(top["matched_required_files"])
        and len(item["matched_input_files"]) == len(top["matched_input_files"])
    ]
    if len(tied) > 1:
        return {
            "software": None,
            "confidence": "ambiguous",
            "reason": "Multiple templates match the uploaded files equally well.",
            "ambiguous_matches": [item["software"] for item in tied],
        }
    return top


def template_defaults(
    target: Target,
    snapshot: SchedulerSnapshot | None,
) -> list[dict[str, Any]]:
    specs = TEMPLATE_SPECS.get(target.name, {})
    defaults: list[dict[str, Any]] = []
    for software, spec in sorted(specs.items()):
        recommendation = _task_profile_recommendation(target, snapshot, spec)
        recommended_queue = recommendation.recommended_now.queue if recommendation else None
        defaults.append(
            {
                "software": software,
                "scheduler": spec.scheduler,
                "task_profile": spec.task_profile,
                "default_ppn": spec.default_ppn,
                "recommended_ppn": recommendation.recommended_ppn if recommendation else None,
                "recommended_queue": recommended_queue,
                "recommended_walltime": _recommended_walltime(snapshot, recommended_queue, spec),
                "required_files": list(spec.required_files),
                "input_extensions": list(spec.input_extensions),
                "executable_label": spec.executable_label,
                "software_family": spec.software_family or spec.software,
                "default_executable_name": spec.default_executable_name,
                "gamma_only_executable_name": spec.gamma_only_executable_name,
                "slurm_launcher": spec.slurm_launcher,
                "notes": spec.notes,
            }
        )
    return defaults


def template_gap_candidates(target: Target) -> list[dict[str, Any]]:
    existing = set(TEMPLATE_SPECS.get(target.name, {}))
    gaps: list[dict[str, Any]] = []
    for software, policy in sorted(target.resolved_task_profiles().items()):
        if software == "default" or software in existing:
            continue
        gaps.append(
            {
                "software": software,
                "task_profile": software,
                "policy": policy,
                "scheduler": target.scheduler,
                "reason": f"Task profile {software} exists on {target.name}, but the template library does not have a submit script template yet.",
            }
        )
    return gaps


def template_library_payload(
    targets: list[Target],
    *,
    selected_target_name: str,
    selected_snapshot: SchedulerSnapshot | None,
) -> dict[str, Any]:
    visible_targets = sorted((target for target in targets if target.kind == "hpc"), key=lambda item: item.name)
    target_cards: list[dict[str, Any]] = []
    current_configured: list[dict[str, Any]] = []
    current_missing: list[dict[str, Any]] = []
    configured_total = 0
    missing_total = 0
    targets_with_templates = 0

    for target in visible_targets:
        snapshot = selected_snapshot if target.name == selected_target_name else None
        configured = template_defaults(target, snapshot)
        missing = template_gap_candidates(target)
        configured_total += len(configured)
        missing_total += len(missing)
        if configured:
            targets_with_templates += 1
        target_cards.append(
            {
                "target": target.name,
                "scheduler": target.scheduler,
                "configured_count": len(configured),
                "missing_count": len(missing),
                "configured_softwares": [item["software"] for item in configured],
                "missing_softwares": [item["software"] for item in missing],
            }
        )
        if target.name == selected_target_name:
            current_configured = [
                {
                    **item,
                    "preview": template_preview(target, software=item["software"], snapshot=snapshot),
                }
                for item in configured
            ]
            current_missing = missing

    return {
        "summary": {
            "hpc_targets": len(visible_targets),
            "targets_with_templates": targets_with_templates,
            "configured_templates": configured_total,
            "missing_candidates": missing_total,
        },
        "targets": target_cards,
        "current_target": {
            "target": selected_target_name,
            "configured": current_configured,
            "missing": current_missing,
            "configured_count": len(current_configured),
            "missing_count": len(current_missing),
        },
    }


def template_preview(
    target: Target,
    *,
    software: str,
    snapshot: SchedulerSnapshot | None,
) -> dict[str, Any]:
    defaults = {item["software"]: item for item in template_defaults(target, snapshot)}
    template_info = defaults.get(software)
    if template_info is None:
        raise RuntimeError(f"Template {software!r} is not supported for {target.name}")

    queue = template_info.get("recommended_queue") or "queue_name"
    ppn = int(template_info.get("recommended_ppn") or template_info["default_ppn"])
    walltime = template_info.get("recommended_walltime")
    input_file = _preview_input_file(target.name, software=software)
    job_name = f"preview-{software}"
    preview: dict[str, Any] = {
        "job_name": job_name,
        "queue": queue,
        "ppn": ppn,
        "walltime": walltime,
        "input_file": input_file,
        "uses_placeholder_queue": template_info.get("recommended_queue") is None,
    }
    try:
        script_name, content = render_generated_script(
            target.name,
            software=software,
            job_name=job_name,
            queue=queue,
            ppn=ppn,
            walltime=walltime,
            input_file=input_file,
        )
    except RuntimeError as exc:
        preview["error"] = str(exc)
        return preview

    preview["script_name"] = script_name
    preview["content"] = content
    return preview


def render_generated_script(
    target_name: str,
    *,
    software: str,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    input_file: str | None,
    output_file: str | None = None,
    local_dir: Path | None = None,
) -> tuple[str, str]:
    spec = TEMPLATE_SPECS.get(target_name, {}).get(software)
    if spec is None:
        raise RuntimeError(f"Template {software!r} is not supported for {target_name}")
    family = spec.software_family or software
    normalized_walltime = normalize_walltime_for_scheduler(spec.scheduler, walltime)

    if family == "cp2k":
        if not input_file:
            raise RuntimeError("CP2K template submission requires a main .inp input file")
        return _render_cp2k_family_script(
            target_name,
            spec=spec,
            job_name=job_name,
            queue=queue,
            ppn=ppn,
            walltime=normalized_walltime,
            input_file=input_file,
            output_file=output_file,
        )

    if family == "vasp":
        if spec.scheduler != "pbs":
            raise RuntimeError(f"Only PBS template rendering is supported right now for {software}")
        return "job.pbs", _render_vasp_family_pbs(
            target_name,
            spec=spec,
            job_name=job_name,
            queue=queue,
            ppn=ppn,
            walltime=normalized_walltime,
            local_dir=local_dir,
        )

    raise RuntimeError(f"Unsupported software template: {software}")


def validate_generated_inputs(
    target_name: str,
    *,
    software: str,
    local_dir: Path,
    input_file: str | None,
) -> str | None:
    spec = TEMPLATE_SPECS.get(target_name, {}).get(software)
    if spec is None:
        raise RuntimeError(f"Template {software!r} is not supported for {target_name}")
    family = spec.software_family or software

    missing = [name for name in spec.required_files if not (local_dir / name).exists()]
    if missing:
        raise RuntimeError(f"Task directory is missing required files for {software}: {', '.join(missing)}")

    if family == "cp2k":
        if not input_file:
            matches = sorted(
                str(path.relative_to(local_dir)).replace("\\", "/")
                for path in local_dir.rglob("*")
                if path.is_file() and any(path.name.lower().endswith(ext.lower()) for ext in spec.input_extensions)
            )
            if len(matches) == 1:
                return matches[0]
            if not matches:
                raise RuntimeError("CP2K template submission requires a main .inp input file")
            raise RuntimeError("CP2K template submission requires selecting an input file")
        normalized_input = normalize_generated_input_file(local_dir, input_file)
        path = local_dir / normalized_input
        if not path.exists():
            raise RuntimeError(f"Selected CP2K input file does not exist: {input_file}")
        return normalized_input
    return input_file


def normalize_generated_input_file(local_dir: Path, input_file: str) -> str:
    raw = str(input_file).replace("\\", "/").strip().lstrip("/")
    pure = PurePosixPath(raw)
    if not pure.parts or any(part in {"", ".."} for part in pure.parts):
        raise RuntimeError(f"Selected input file path is invalid: {input_file}")
    direct = Path(*pure.parts)
    if (local_dir / direct).exists():
        return direct.as_posix()
    if len(pure.parts) > 1:
        stripped = Path(*pure.parts[1:])
        if (local_dir / stripped).exists():
            return stripped.as_posix()
    return direct.as_posix()


def _task_profile_recommendation(target: Target, snapshot: SchedulerSnapshot | None, spec: TemplateSpec):
    if snapshot is None:
        return None
    return task_profile_recommendation(snapshot.queues, target.resolved_task_profiles(), spec.task_profile)


def _recommended_walltime(snapshot: SchedulerSnapshot | None, queue_name: str | None, spec: TemplateSpec) -> str | None:
    if snapshot and queue_name:
        for queue in snapshot.queues:
            if queue.name == queue_name and queue.time_limit:
                return normalize_walltime_for_scheduler(spec.scheduler, queue.time_limit)
    return normalize_walltime_for_scheduler(spec.scheduler, spec.default_walltime)


def normalize_walltime_for_scheduler(scheduler: str, walltime: str | None) -> str | None:
    text = str(walltime or "").strip()
    if not text:
        return None
    if text.upper() in {"UNLIMITED", "INFINITE", "INFINITY", "NONE", "N/A", "-"}:
        return None
    total_seconds = _parse_walltime_to_seconds(text)
    if total_seconds is None:
        raise RuntimeError(
            f"Invalid walltime {text!r}. Use HH:MM[:SS], D-HH:MM[:SS], or forms like 2d 6h 30m."
        )
    scheduler_name = scheduler.lower()
    if scheduler_name == "pbs":
        return _format_pbs_walltime(total_seconds)
    if scheduler_name == "slurm":
        return _format_slurm_walltime(total_seconds)
    raise RuntimeError(f"Unsupported scheduler for walltime normalization: {scheduler}")


def _parse_walltime_to_seconds(text: str) -> int | None:
    slurm_match = re.fullmatch(r"(?P<days>\d+)-(?P<hours>\d{1,2}):(?P<minutes>\d{1,2})(?::(?P<seconds>\d{1,2}))?", text)
    if slurm_match:
        days = int(slurm_match.group("days"))
        hours = int(slurm_match.group("hours"))
        minutes = int(slurm_match.group("minutes"))
        seconds = int(slurm_match.group("seconds") or "0")
        if hours >= 24 or minutes >= 60 or seconds >= 60:
            return None
        return (((days * 24) + hours) * 60 + minutes) * 60 + seconds

    colon_parts = text.split(":")
    if len(colon_parts) in {2, 3} and all(part.isdigit() for part in colon_parts):
        hours = int(colon_parts[0])
        minutes = int(colon_parts[1])
        seconds = int(colon_parts[2]) if len(colon_parts) == 3 else 0
        if minutes >= 60 or seconds >= 60:
            return None
        return (hours * 60 + minutes) * 60 + seconds

    compact = text.replace(" ", "")
    token_matches = list(re.finditer(r"(\d+)([dhmsDHMS])", compact))
    if token_matches and "".join(match.group(0) for match in token_matches) == compact:
        total_seconds = 0
        multipliers = {"d": 86400, "h": 3600, "m": 60, "s": 1}
        for match in token_matches:
            total_seconds += int(match.group(1)) * multipliers[match.group(2).lower()]
        return total_seconds
    return None


def _format_pbs_walltime(total_seconds: int) -> str:
    hours, remainder = divmod(max(total_seconds, 0), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}"


def _format_slurm_walltime(total_seconds: int) -> str:
    total_seconds = max(total_seconds, 0)
    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    if days > 0:
        return f"{days}-{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _preview_input_file(target_name: str, *, software: str) -> str | None:
    spec = TEMPLATE_SPECS.get(target_name, {}).get(software)
    if spec is None:
        return None
    if spec.input_extensions:
        return f"main{spec.input_extensions[0]}"
    return None


def _cp2k_env(target_name: str) -> tuple[str, str]:
    if target_name == "zstu_grjin":
        setup = "/public/home/grjin/cwh/cp2k-2026.1/tools/toolchain/install/setup"
        home = "/public/home/grjin/cwh/cp2k-2026.1/exe"
        return setup, home
    if target_name == "zstu_zqjiang":
        setup = "/public/home/zqjiang/cwh/cp2k-2026.1/tools/toolchain/install/setup"
        home = "/public/home/zqjiang/cwh/cp2k-2026.1/exe"
        return setup, home
    raise RuntimeError(f"CP2K environment is not configured for {target_name}")


def _cp2k_module_name(target_name: str) -> str:
    if target_name == "gengzi":
        return "CP2K/2024.3-intel"
    raise RuntimeError(f"CP2K module environment is not configured for {target_name}")


def _cp2k_data_dir(target_name: str) -> str | None:
    if target_name == "gengzi":
        return "/opt/gengzi/pub/softwares/CP2K/2024.3-intel/data"
    return None


def _render_cp2k_family_script(
    target_name: str,
    *,
    spec: TemplateSpec,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    input_file: str,
    output_file: str | None,
) -> tuple[str, str]:
    executable_name = spec.default_executable_name or "cp2k.psmp"
    if spec.scheduler == "pbs":
        return (
            "job.pbs",
            _render_cp2k_pbs(
                target_name,
                job_name=job_name,
                queue=queue,
                ppn=ppn,
                walltime=walltime,
                input_file=input_file,
                output_file=output_file,
                executable_name=executable_name,
            ),
        )
    if spec.scheduler == "slurm":
        return (
            "job.slurm",
            _render_cp2k_slurm(
                target_name,
                spec=spec,
                job_name=job_name,
                queue=queue,
                ppn=ppn,
                walltime=walltime,
                input_file=input_file,
                output_file=output_file,
                executable_name=executable_name,
            ),
        )
    raise RuntimeError(f"Unsupported scheduler for CP2K template: {spec.scheduler}")


def _render_cp2k_pbs(
    target_name: str,
    *,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    input_file: str,
    output_file: str | None,
    executable_name: str,
) -> str:
    setup_path, cp2k_home = _cp2k_env(target_name)
    output_file = output_file or f"{Path(input_file).stem}.out"
    lines = [
        "#!/bin/bash",
        f"#PBS -N {job_name}",
        f"#PBS -l nodes=1:ppn={ppn}",
        f"#PBS -q {queue}",
        "#PBS -j oe",
    ]
    if walltime:
        lines.append(f"#PBS -l walltime={walltime}")
    lines.extend(
        [
            "",
            "cd $PBS_O_WORKDIR",
            "",
            "# Auto-generated CP2K submission script",
            f"source {setup_path}",
            f"export CP2K_HOME={cp2k_home}",
            "export PATH=$PATH:$CP2K_HOME/bin",
            "export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:$CP2K_HOME/lib64",
            "TOTAL_CORES=`cat $PBS_NODEFILE | wc -l`",
            "export OMP_NUM_THREADS=1",
            "MPI_RANKS=$((TOTAL_CORES / OMP_NUM_THREADS))",
            f'INPUT_FILE="{input_file}"',
            f'OUTPUT_FILE="{output_file}"',
            'echo "Starting CP2K job..."',
            f'mpirun -np $MPI_RANKS -x OMP_NUM_THREADS=$OMP_NUM_THREADS {executable_name} -i $INPUT_FILE -o $OUTPUT_FILE',
            'echo "CP2K job finished."',
            "",
        ]
    )
    return "\n".join(lines)


def _render_cp2k_slurm(
    target_name: str,
    *,
    spec: TemplateSpec,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    input_file: str,
    output_file: str | None,
    executable_name: str,
) -> str:
    module_name = _cp2k_module_name(target_name)
    data_dir = _cp2k_data_dir(target_name)
    launcher = spec.slurm_launcher or "srun"
    output_file = output_file or f"{Path(input_file).stem}.out"
    lines = [
        "#!/bin/bash",
        f"#SBATCH --job-name={job_name}",
        f"#SBATCH --partition={queue}",
        "#SBATCH --nodes=1",
        f"#SBATCH --ntasks-per-node={ppn}",
        "#SBATCH --output=slurm-%j.out",
    ]
    if walltime:
        lines.append(f"#SBATCH --time={walltime}")
    lines.extend(
        [
            "",
            "cd $SLURM_SUBMIT_DIR",
            "",
            "# Auto-generated CP2K submission script",
            f"module load {module_name}",
            *( [f"export CP2K_DATA_DIR={data_dir}"] if data_dir else [] ),
            "export OMP_NUM_THREADS=1",
            f'INPUT_FILE="{input_file}"',
            f'OUTPUT_FILE="{output_file}"',
            'echo "Starting CP2K job..."',
            _cp2k_slurm_launcher_line(launcher, executable_name),
            'echo "CP2K job finished."',
            "",
        ]
    )
    return "\n".join(lines)


def _cp2k_slurm_launcher_line(launcher: str, executable_name: str) -> str:
    if launcher == "mpirun":
        return f"mpirun -np ${{SLURM_NTASKS:-1}} {executable_name} -i $INPUT_FILE -o $OUTPUT_FILE"
    if launcher == "srun":
        return f"srun {executable_name} -i $INPUT_FILE -o $OUTPUT_FILE"
    raise RuntimeError(f"Unsupported Slurm launcher for CP2K template: {launcher}")


def _render_vasp_pbs(
    target_name: str,
    *,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    executable_name: str,
) -> str:
    if target_name != "zstu_grjin":
        raise RuntimeError(f"VASP template is not available for {target_name}")
    lines = [
        "#!/bin/bash",
        f"#PBS -N {job_name}",
        f"#PBS -l nodes=1:ppn={ppn}",
        f"#PBS -q {queue}",
        "#PBS -j oe",
    ]
    if walltime:
        lines.append(f"#PBS -l walltime={walltime}")
    lines.extend(
        [
            "",
            "cd $PBS_O_WORKDIR",
            "",
            "# Auto-generated VASP submission script",
            "source $HOME/intel/oneapi/setvars.sh",
            "module load mathlib/hdf5/intel/1.12.0",
            "NP=`cat $PBS_NODEFILE | wc -l`",
            f"VASP_EXEC=$HOME/cwh/vasp.6.5.1/vasp.6.5.1/bin/{executable_name}",
            'echo "Starting VASP job on $NP processors"',
            'echo "Running: $VASP_EXEC"',
            "mpirun -np $NP $VASP_EXEC > vasp.out",
            'echo "VASP job finished"',
            "",
        ]
    )
    return "\n".join(lines)


def _render_vasp_family_pbs(
    target_name: str,
    *,
    spec: TemplateSpec,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    local_dir: Path | None,
) -> str:
    executable_name = _resolve_vasp_family_executable(spec, local_dir=local_dir)
    return _render_vasp_pbs(
        target_name,
        job_name=job_name,
        queue=queue,
        ppn=ppn,
        walltime=walltime,
        executable_name=executable_name,
    )


def _resolve_vasp_family_executable(spec: TemplateSpec, *, local_dir: Path | None) -> str:
    default_executable = spec.default_executable_name or "vasp_std"
    gamma_executable = spec.gamma_only_executable_name
    if local_dir is None or not gamma_executable:
        return default_executable
    kpoints_path = local_dir / "KPOINTS"
    if _is_gamma_only_kpoints(kpoints_path):
        return gamma_executable
    return default_executable


def _is_gamma_only_kpoints(path: Path) -> bool:
    if not path.exists():
        return False
    lines = [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    if len(lines) < 4:
        return False
    mode = lines[2].lower()
    if "line" in mode:
        return False
    tokens = lines[3].split()
    if len(tokens) < 3:
        return False
    try:
        mesh = [int(float(token)) for token in tokens[:3]]
    except ValueError:
        return False
    return mesh == [1, 1, 1]
