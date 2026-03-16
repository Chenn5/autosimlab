from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
        ),
        "vasp": TemplateSpec(
            software="vasp",
            scheduler="pbs",
            default_ppn=32,
            task_profile="vasp",
            required_files=("INCAR", "KPOINTS", "POSCAR", "POTCAR"),
            input_extensions=(),
            executable_label="vasp_std",
            notes="生成 PBS 脚本并使用 grjin 的 VASP 6.5.1 环境。",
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
        ),
    },
}


def supported_templates(target_name: str) -> list[str]:
    return sorted(TEMPLATE_SPECS.get(target_name, {}).keys())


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
                "notes": spec.notes,
            }
        )
    return defaults


def render_generated_script(
    target_name: str,
    *,
    software: str,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    input_file: str | None,
) -> tuple[str, str]:
    spec = TEMPLATE_SPECS.get(target_name, {}).get(software)
    if spec is None:
        raise RuntimeError(f"Template {software!r} is not supported for {target_name}")

    if spec.scheduler != "pbs":
        raise RuntimeError(f"Only PBS template rendering is supported right now for {software}")

    if software == "cp2k":
        if not input_file:
            raise RuntimeError("CP2K template submission requires a main .inp input file")
        return "job.pbs", _render_cp2k_pbs(target_name, job_name=job_name, queue=queue, ppn=ppn, walltime=walltime, input_file=input_file)

    if software == "vasp":
        return "job.pbs", _render_vasp_pbs(target_name, job_name=job_name, queue=queue, ppn=ppn, walltime=walltime)

    raise RuntimeError(f"Unsupported software template: {software}")


def validate_generated_inputs(
    target_name: str,
    *,
    software: str,
    local_dir: Path,
    input_file: str | None,
) -> None:
    spec = TEMPLATE_SPECS.get(target_name, {}).get(software)
    if spec is None:
        raise RuntimeError(f"Template {software!r} is not supported for {target_name}")

    missing = [name for name in spec.required_files if not (local_dir / name).exists()]
    if missing:
        raise RuntimeError(f"Task directory is missing required files for {software}: {', '.join(missing)}")

    if software == "cp2k":
        if not input_file:
            raise RuntimeError("CP2K template submission requires selecting an input file")
        path = local_dir / input_file
        if not path.exists():
            raise RuntimeError(f"Selected CP2K input file does not exist: {input_file}")


def _task_profile_recommendation(target: Target, snapshot: SchedulerSnapshot | None, spec: TemplateSpec):
    if snapshot is None:
        return None
    return task_profile_recommendation(snapshot.queues, target.resolved_task_profiles(), spec.task_profile)


def _recommended_walltime(snapshot: SchedulerSnapshot | None, queue_name: str | None, spec: TemplateSpec) -> str | None:
    if snapshot and queue_name:
        for queue in snapshot.queues:
            if queue.name == queue_name and queue.time_limit:
                return queue.time_limit
    return spec.default_walltime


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


def _render_cp2k_pbs(
    target_name: str,
    *,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
    input_file: str,
) -> str:
    setup_path, cp2k_home = _cp2k_env(target_name)
    output_file = f"{Path(input_file).stem}.out"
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
            'mpirun -np $MPI_RANKS -x OMP_NUM_THREADS=$OMP_NUM_THREADS cp2k.psmp -i $INPUT_FILE > $OUTPUT_FILE',
            'echo "CP2K job finished."',
            "",
        ]
    )
    return "\n".join(lines)


def _render_vasp_pbs(
    target_name: str,
    *,
    job_name: str,
    queue: str,
    ppn: int,
    walltime: str | None,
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
            "VASP_EXEC=$HOME/cwh/vasp.6.5.1/vasp.6.5.1/bin/vasp_std",
            'echo "Starting VASP job on $NP processors"',
            'echo "Running: $VASP_EXEC"',
            "mpirun -np $NP $VASP_EXEC > vasp.out",
            'echo "VASP job finished"',
            "",
        ]
    )
    return "\n".join(lines)
