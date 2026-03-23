from __future__ import annotations

import math
import re
import statistics
import time
from pathlib import Path
from typing import Any


def parse_file_exists(paths: list[Path], *, now_epoch_s: float | None = None, **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"exists": False, "size_bytes": 0, "mtime_epoch_s": None}
    stat_result = path.stat()
    return {
        "exists": True,
        "size_bytes": int(stat_result.st_size),
        "mtime_epoch_s": int(stat_result.st_mtime),
    }


def parse_file_glob_exists(paths: list[Path], *, now_epoch_s: float | None = None, **_: Any) -> dict[str, Any]:
    matched = sorted(str(path) for path in paths if path.exists())
    mtimes = [int(Path(item).stat().st_mtime) for item in matched]
    return {
        "matched_paths": matched,
        "matched_count": len(matched),
        "latest_mtime_epoch_s": max(mtimes) if mtimes else None,
    }


def parse_file_group_exists(paths: list[Path], *, now_epoch_s: float | None = None, **_: Any) -> dict[str, Any]:
    existing = [path for path in paths if path.exists()]
    missing = [str(path) for path in paths if not path.exists()]
    return {
        "exists_all": len(existing) == len(paths) and bool(paths),
        "exists_any": bool(existing),
        "missing_files": missing,
    }


def parse_file_freshness(paths: list[Path], *, now_epoch_s: float | None = None, **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"exists": False, "age_s": math.inf, "mtime_epoch_s": None, "size_bytes": 0}
    stat_result = path.stat()
    now = now_epoch_s if now_epoch_s is not None else time.time()
    return {
        "exists": True,
        "age_s": max(0.0, float(now) - float(stat_result.st_mtime)),
        "mtime_epoch_s": int(stat_result.st_mtime),
        "size_bytes": int(stat_result.st_size),
    }


def parse_cp2k_main_out(paths: list[Path], *, max_scf: int | None = None, **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return _empty_main_out_payload()
    text = path.read_text(encoding="utf-8", errors="replace")
    success_found = "PROGRAM ENDED AT" in text
    fatal_patterns = [
        r"\bABORT\b",
        r"SCF run NOT converged",
        r"Cholesky.*failed",
        r"\bNaN\b",
        r"\bERROR\b",
    ]
    fatal_messages: list[str] = []
    for pattern in fatal_patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            line = _line_for_offset(text, match.start())
            if line not in fatal_messages:
                fatal_messages.append(line)
    last_converged = _last_regex_int(text, r"SCF run converged in\s+(\d+)\s+steps")
    last_not_converged = _last_regex_int(text, r"SCF run NOT converged(?: after)?\s+(\d+)\s+steps")
    last_scf_status = "unknown"
    last_scf_steps = None
    last_converged_pos = _last_regex_end(text, r"SCF run converged")
    last_not_converged_pos = _last_regex_end(text, r"SCF run NOT converged")
    if last_converged_pos or last_not_converged_pos:
        if last_not_converged_pos > last_converged_pos:
            last_scf_status = "not_converged"
            last_scf_steps = last_not_converged
        else:
            last_scf_status = "converged"
            last_scf_steps = last_converged
    geo_step = _last_regex_int(
        text,
        r"(?:Informations at step|OPTIMIZATION STEP:|STEP NUMBER)\s+(\d+)",
    )
    cell_opt_step = _last_regex_int(
        text,
        r"(?:CELL OPTIMIZATION STEP|Informations at step|STEP NUMBER)\s+(\d+)",
    )
    near_max_scf_ratio = None
    if max_scf and last_scf_steps is not None and max_scf > 0:
        near_max_scf_ratio = float(last_scf_steps) / float(max_scf)
    return {
        "success_found": success_found,
        "fatal_count": len(fatal_messages),
        "fatal_messages": fatal_messages,
        "last_scf_status": last_scf_status,
        "last_scf_steps": last_scf_steps,
        "near_max_scf_ratio": near_max_scf_ratio,
        "geo_step_if_detectable": geo_step,
        "cell_opt_step_if_detectable": cell_opt_step,
        "timing_summary_if_present": None,
    }


def parse_cp2k_main_out_status(paths: list[Path], *, max_scf: int | None = None, **kwargs: Any) -> dict[str, Any]:
    return parse_cp2k_main_out(paths, max_scf=max_scf, **kwargs)


def parse_cp2k_ener_table(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {
            "rows": [],
            "step_count": 0,
            "latest_md_step": 0,
            "latest_time_fs": None,
            "latest_temperature_K": None,
            "latest_total_or_conserved_energy": None,
            "latest_potential_energy": None,
            "latest_cpu_time_per_step": None,
            "cpu_time_series_kind": None,
        }
    raw_rows: list[dict[str, float | None]] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) < 5 or not parts[0].lstrip("+-").isdigit():
            continue
        raw_rows.append(
            {
                "md_step": float(parts[0]),
                "time_fs": _safe_float(parts[1]),
                "kinetic_energy": _safe_float(parts[2]),
                "temperature_K": _safe_float(parts[3]),
                "potential_energy": _safe_float(parts[4]),
                "total_or_conserved_energy": _safe_float(parts[5]) if len(parts) > 5 else None,
                "raw_cpu_time": _safe_float(parts[6]) if len(parts) > 6 else None,
            }
        )
    cpu_series_kind, cpu_time_per_step = _normalize_cp2k_used_time_series(
        [_safe_float(row.get("raw_cpu_time")) for row in raw_rows]
    )
    rows: list[dict[str, float | None]] = []
    for index, row in enumerate(raw_rows):
        item = dict(row)
        item["cpu_time_per_step"] = cpu_time_per_step[index]
        rows.append(item)
    latest = rows[-1] if rows else {}
    return {
        "rows": rows,
        "step_count": len(rows),
        "latest_md_step": int(latest.get("md_step") or 0),
        "latest_time_fs": latest.get("time_fs"),
        "latest_temperature_K": latest.get("temperature_K"),
        "latest_total_or_conserved_energy": latest.get("total_or_conserved_energy"),
        "latest_potential_energy": latest.get("potential_energy"),
        "latest_cpu_time_per_step": latest.get("cpu_time_per_step"),
        "cpu_time_series_kind": cpu_series_kind,
    }


def parse_extxyz_multiframe(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"frame_count": 0, "last_frame": None, "cell_by_frame": [], "comment_by_frame": []}
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    frames: list[dict[str, Any]] = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if not line.lstrip("+-").isdigit():
            break
        atom_count = int(line)
        if index + 1 >= len(lines):
            break
        comment = lines[index + 1]
        atom_lines = lines[index + 2 : index + 2 + atom_count]
        frames.append(
            {
                "atom_count": atom_count,
                "comment": comment,
                "atoms": atom_lines,
            }
        )
        index += atom_count + 2
    return {
        "frame_count": len(frames),
        "last_frame": frames[-1] if frames else None,
        "cell_by_frame": [],
        "comment_by_frame": [frame["comment"] for frame in frames],
    }


def parse_cp2k_xyz_forces(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {
            "step_count": 0,
            "per_step_force_norms": [],
            "max_force_by_step": [],
            "rms_force_by_step": [],
            "latest_frame": None,
            "latest_max_force": None,
            "latest_rms_force": None,
        }
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    index = 0
    frames: list[dict[str, Any]] = []
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if not line.lstrip("+-").isdigit():
            break
        atom_count = int(line)
        if index + 1 >= len(lines):
            break
        comment = lines[index + 1]
        atom_lines = lines[index + 2 : index + 2 + atom_count]
        norms: list[float] = []
        for atom_line in atom_lines:
            parts = atom_line.split()
            if len(parts) < 4:
                continue
            fx = _safe_float(parts[-3])
            fy = _safe_float(parts[-2])
            fz = _safe_float(parts[-1])
            if fx is None or fy is None or fz is None:
                continue
            norms.append(math.sqrt(fx**2 + fy**2 + fz**2))
        if norms:
            rms = math.sqrt(sum(item**2 for item in norms) / len(norms))
            frames.append(
                {
                    "comment": comment,
                    "max_force": max(norms),
                    "rms_force": rms,
                    "force_norms": norms,
                }
            )
        index += atom_count + 2
    latest = frames[-1] if frames else None
    return {
        "step_count": len(frames),
        "per_step_force_norms": [item["force_norms"] for item in frames],
        "max_force_by_step": [item["max_force"] for item in frames],
        "rms_force_by_step": [item["rms_force"] for item in frames],
        "latest_frame": latest,
        "latest_max_force": latest["max_force"] if latest else None,
        "latest_rms_force": latest["rms_force"] if latest else None,
    }


def parse_cp2k_cell_table(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"rows": [], "step": None, "latest_volume": None}
    rows: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) >= 8 and parts[0].lstrip("+-").isdigit():
            rows.append(
                {
                    "step": int(parts[0]),
                    "a": _safe_float(parts[1]),
                    "b": _safe_float(parts[2]),
                    "c": _safe_float(parts[3]),
                    "alpha": _safe_float(parts[4]),
                    "beta": _safe_float(parts[5]),
                    "gamma": _safe_float(parts[6]),
                    "volume": _safe_float(parts[7]),
                }
            )
    latest = rows[-1] if rows else {}
    return {"rows": rows, "step": latest.get("step"), "latest_volume": latest.get("volume")}


def parse_cp2k_restart_text(paths: list[Path], *, now_epoch_s: float | None = None, **_: Any) -> dict[str, Any]:
    freshness = parse_file_freshness(paths, now_epoch_s=now_epoch_s)
    path = _first_existing_path(paths)
    maybe_last_step = None
    if path is not None:
        text = path.read_text(encoding="utf-8", errors="replace")
        maybe_last_step = _last_regex_int(text, r"(?:STEP NUMBER|Informations at step)\s+(\d+)")
    return {
        **freshness,
        "maybe_last_step": maybe_last_step,
    }


def parse_cp2k_bandstructure_text(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"exists": False, "line_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {
        "exists": True,
        "line_count": len(text.splitlines()),
    }


def parse_cp2k_stress_table(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"rows": [], "step": None, "latest_stress_norm_or_pressure": None, "unit_hint": None}
    rows: list[dict[str, Any]] = []
    unit_hint = None
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            lowered = stripped.lower()
            if "gpa" in lowered:
                unit_hint = "gpa"
            elif re.search(r"\bbar\b", lowered):
                unit_hint = "bar"
            elif "mpa" in lowered:
                unit_hint = "mpa"
            continue
        parts = stripped.split()
        if len(parts) >= 2 and parts[0].lstrip("+-").isdigit():
            values = [_safe_float(item) for item in parts[1:]]
            scalar = next((item for item in reversed(values) if item is not None), None)
            rows.append(
                {
                    "step": int(parts[0]),
                    "stress_tensor": values,
                    "stress_norm_or_pressure": scalar,
                }
            )
    latest = rows[-1] if rows else {}
    return {
        "rows": rows,
        "step": latest.get("step"),
        "latest_stress_norm_or_pressure": latest.get("stress_norm_or_pressure"),
        "unit_hint": unit_hint,
    }


def parse_cp2k_dos_text(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"rows": [], "fermi_if_present": None}
    rows: list[dict[str, Any]] = []
    fermi = None
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            if "fermi" in stripped.lower():
                values = re.findall(r"[+-]?\d+(?:\.\d+)?", stripped)
                if values:
                    fermi = _safe_float(values[-1])
            continue
        parts = stripped.split()
        if len(parts) >= 2:
            energy = _safe_float(parts[0])
            dos = _safe_float(parts[1])
            if energy is None or dos is None:
                continue
            rows.append({"energy": energy, "dos": dos})
    return {"rows": rows, "fermi_if_present": fermi}


def parse_cp2k_pdos_text(paths: list[Path], **_: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    fermi = None
    series_labels: list[str] = []
    for path in sorted(path for path in paths if path.exists()):
        label = path.stem
        series_labels.append(label)
        for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                if "fermi" in stripped.lower():
                    values = re.findall(r"[+-]?\d+(?:\.\d+)?", stripped)
                    if values:
                        fermi = _safe_float(values[-1])
                continue
            parts = stripped.split()
            if len(parts) >= 2:
                energy = _safe_float(parts[0])
                pdos = _safe_float(parts[1])
                if energy is None or pdos is None:
                    continue
                rows.append({"series_label": label, "energy": energy, "pdos": pdos})
    return {"rows": rows, "fermi_if_present": fermi, "series_labels": series_labels}


def parse_cp2k_cartesian_eigs(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"rows": []}
    rows: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) >= 2 and parts[0].lstrip("+-").isdigit():
            frequency = _safe_float(parts[1])
            if frequency is None:
                continue
            rows.append({"mode_index": int(parts[0]), "frequency_cm-1": frequency})
    return {"rows": rows}


PARSER_REGISTRY = {
    "file_exists": parse_file_exists,
    "file_group_exists": parse_file_group_exists,
    "file_glob_exists": parse_file_glob_exists,
    "file_freshness": parse_file_freshness,
    "cp2k_main_out": parse_cp2k_main_out,
    "cp2k_main_out_status": parse_cp2k_main_out_status,
    "cp2k_ener_table": parse_cp2k_ener_table,
    "extxyz_multiframe": parse_extxyz_multiframe,
    "cp2k_xyz_forces": parse_cp2k_xyz_forces,
    "cp2k_cell_table": parse_cp2k_cell_table,
    "cp2k_restart_text": parse_cp2k_restart_text,
    "cp2k_bandstructure_text": parse_cp2k_bandstructure_text,
    "cp2k_stress_table": parse_cp2k_stress_table,
    "cp2k_dos_text": parse_cp2k_dos_text,
    "cp2k_pdos_text": parse_cp2k_pdos_text,
    "cp2k_cartesian_eigs": parse_cp2k_cartesian_eigs,
}


def parse_with_registry(parser_name: str, paths: list[Path], **kwargs: Any) -> dict[str, Any]:
    try:
        parser = PARSER_REGISTRY[parser_name]
    except KeyError as exc:
        raise RuntimeError(f"Unsupported CP2K parser {parser_name!r}") from exc
    return parser(paths, **kwargs)


def _first_existing_path(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def _safe_float(value: Any) -> float | None:
    try:
        return float(str(value).replace("D", "E").replace("d", "e"))
    except Exception:
        return None


def _normalize_cp2k_used_time_series(values: list[float | None]) -> tuple[str | None, list[float | None]]:
    finite = [float(item) for item in values if item is not None]
    if len(finite) < 2:
        return None, [item if item is not None else None for item in values]
    monotonic = all(curr >= prev for prev, curr in zip(finite, finite[1:]))
    diffs = [curr - prev for prev, curr in zip(finite, finite[1:])]
    positive_diffs = [item for item in diffs if item > 0]
    raw_median = statistics.median(finite)
    diff_median = statistics.median(positive_diffs) if positive_diffs else 0.0
    looks_cumulative = bool(
        monotonic
        and positive_diffs
        and raw_median > 0
        and finite[-1] >= raw_median * 1.5
        and diff_median <= raw_median
    )
    if not looks_cumulative:
        return "per_step", [item if item is not None else None for item in values]
    normalized: list[float | None] = []
    previous: float | None = None
    for item in values:
        if item is None:
            normalized.append(None)
            previous = None
            continue
        if previous is None:
            normalized.append(None)
        else:
            normalized.append(max(0.0, float(item) - previous))
        previous = float(item)
    return "cumulative", normalized


def _line_for_offset(text: str, offset: int) -> str:
    line_start = text.rfind("\n", 0, offset) + 1
    line_end = text.find("\n", offset)
    if line_end < 0:
        line_end = len(text)
    return text[line_start:line_end].strip()


def _last_regex_int(text: str, pattern: str) -> int | None:
    matches = list(re.finditer(pattern, text, flags=re.IGNORECASE))
    if not matches:
        return None
    return int(matches[-1].group(1))


def _last_regex_end(text: str, pattern: str) -> int:
    matches = list(re.finditer(pattern, text, flags=re.IGNORECASE))
    if not matches:
        return -1
    return matches[-1].end()


def _empty_main_out_payload() -> dict[str, Any]:
    return {
        "success_found": False,
        "fatal_count": 0,
        "fatal_messages": [],
        "last_scf_status": "unknown",
        "last_scf_steps": None,
        "near_max_scf_ratio": None,
        "geo_step_if_detectable": None,
        "cell_opt_step_if_detectable": None,
        "timing_summary_if_present": None,
    }
