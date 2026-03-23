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


def parse_cp2k_main_out(
    paths: list[Path],
    *,
    max_scf: int | None = None,
    eps_scf: float | None = None,
    **_: Any,
) -> dict[str, Any]:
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
    last_converged = _last_regex_int(text, r"SCF run converged(?: in\s+(\d+)\s+steps)?")
    last_not_converged = _last_regex_int(text, r"SCF run NOT converged(?: after)?(?:\s+(\d+)\s+steps)?")
    inner_loop_max_hits = [
        int(item)
        for item in re.findall(
            r"Leaving inner SCF loop after reaching\s+(\d+)\s+steps",
            text,
            flags=re.IGNORECASE,
        )
    ]
    last_inner_loop_max = inner_loop_max_hits[-1] if inner_loop_max_hits else None
    last_scf_status = "unknown"
    last_scf_steps = None
    last_converged_pos = _last_regex_end(text, r"SCF run converged")
    last_not_converged_pos = _last_regex_end(text, r"SCF run NOT converged")
    last_inner_loop_max_pos = _last_regex_end(text, r"Leaving inner SCF loop after reaching\s+\d+\s+steps")
    latest_position = max(last_converged_pos, last_not_converged_pos, last_inner_loop_max_pos)
    if latest_position >= 0:
        if latest_position == last_not_converged_pos:
            last_scf_status = "not_converged"
            last_scf_steps = last_not_converged
        elif latest_position == last_converged_pos:
            last_scf_status = "converged"
            last_scf_steps = last_converged
        else:
            last_scf_status = "inner_loop_max_hit"
            last_scf_steps = last_inner_loop_max
    geo_step = _last_regex_int(
        text,
        r"(?:Informations at step|OPTIMIZATION STEP:|STEP NUMBER)\s+(\d+)",
    )
    cell_opt_step = _last_regex_int(
        text,
        r"(?:CELL OPTIMIZATION STEP|Informations at step|STEP NUMBER)\s+(\d+)",
    )
    final_total_energy_au = _last_regex_float(
        text,
        r"ENERGY\|\s+Total FORCE_EVAL.*?([+-]?\d+(?:\.\d+)?(?:[EeDd][+-]?\d+)?)",
    )
    scf_cycles = _extract_cp2k_scf_cycles(text, eps_scf=eps_scf)
    if last_scf_steps is None and scf_cycles:
        last_cycle_steps = _safe_int(scf_cycles[-1].get("iterations_count"))
        if last_cycle_steps > 0:
            last_scf_steps = last_cycle_steps
    near_max_scf_ratio = None
    if max_scf and last_scf_steps is not None and max_scf > 0:
        near_max_scf_ratio = float(last_scf_steps) / float(max_scf)
    scf_summary = _summarize_scf_cycles(scf_cycles)
    optimization_steps = _extract_cp2k_optimization_steps(text)
    optimization_summary = _summarize_optimization_steps(optimization_steps)
    return {
        "success_found": success_found,
        "fatal_count": len(fatal_messages),
        "fatal_messages": fatal_messages,
        "last_scf_status": last_scf_status,
        "last_scf_steps": last_scf_steps,
        "near_max_scf_ratio": near_max_scf_ratio,
        "inner_loop_max_hit_count": len(inner_loop_max_hits),
        "last_inner_loop_max_steps": last_inner_loop_max,
        "final_total_energy_au": final_total_energy_au,
        "scf_cycles": scf_cycles,
        **scf_summary,
        "optimization_steps": optimization_steps,
        **optimization_summary,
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
        return {
            "rows": [],
            "step_count": 0,
            "step": None,
            "latest_a": None,
            "latest_b": None,
            "latest_c": None,
            "latest_alpha": None,
            "latest_beta": None,
            "latest_gamma": None,
            "latest_volume": None,
        }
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
    return {
        "rows": rows,
        "step_count": len(rows),
        "step": latest.get("step"),
        "latest_a": latest.get("a"),
        "latest_b": latest.get("b"),
        "latest_c": latest.get("c"),
        "latest_alpha": latest.get("alpha"),
        "latest_beta": latest.get("beta"),
        "latest_gamma": latest.get("gamma"),
        "latest_volume": latest.get("volume"),
    }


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
        return {
            "exists": False,
            "line_count": 0,
            "rows": [],
            "kpoint_count": 0,
            "band_count": 0,
            "vbm": None,
            "cbm": None,
            "band_gap": None,
            "gap_kind": None,
            "flat_band_count": 0,
            "flat_band_near_fermi_count": 0,
            "continuity_issue_count": 0,
            "max_neighbor_jump": None,
        }
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = _extract_cp2k_band_rows(text)
    band_summary = _summarize_band_rows(rows)
    return {
        "exists": True,
        "line_count": len(text.splitlines()),
        "rows": rows,
        **band_summary,
    }


def parse_cp2k_stress_table(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {
            "rows": [],
            "step_count": 0,
            "step": None,
            "latest_stress_norm_or_pressure": None,
            "latest_pressure": None,
            "unit_hint": None,
        }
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
            pressure = None
            if len(values) >= 3 and all(item is not None for item in values[:3]):
                pressure = -float(values[0] + values[1] + values[2]) / 3.0
            rows.append(
                {
                    "step": int(parts[0]),
                    "stress_tensor": values,
                    "stress_norm_or_pressure": scalar,
                    "pressure": pressure,
                }
            )
    latest = rows[-1] if rows else {}
    return {
        "rows": rows,
        "step_count": len(rows),
        "step": latest.get("step"),
        "latest_stress_norm_or_pressure": latest.get("stress_norm_or_pressure"),
        "latest_pressure": latest.get("pressure"),
        "unit_hint": unit_hint,
    }


def parse_cp2k_dos_text(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {
            "rows": [],
            "fermi_if_present": None,
            "dos_at_fermi": None,
            "roughness_ratio": None,
            "occupied_energy_max": None,
        }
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
            occupation = _safe_float(parts[1]) if len(parts) >= 3 else None
            if len(parts) >= 3:
                projected = [_safe_float(item) for item in parts[2:]]
                finite_projected = [float(item) for item in projected if item is not None]
                dos = sum(finite_projected) if finite_projected else None
            else:
                dos = _safe_float(parts[1])
            if energy is None or dos is None:
                continue
            rows.append({"energy": energy, "dos": dos, "occupation": occupation})
    dos_summary = _summarize_dos_rows(rows, fermi=fermi)
    return {"rows": rows, "fermi_if_present": fermi, **dos_summary}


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
                occupation = _safe_float(parts[1]) if len(parts) >= 3 else None
                if len(parts) >= 3:
                    projected = [_safe_float(item) for item in parts[2:]]
                    finite_projected = [float(item) for item in projected if item is not None]
                    pdos = sum(finite_projected) if finite_projected else None
                else:
                    pdos = _safe_float(parts[1])
                if energy is None or pdos is None:
                    continue
                rows.append({"series_label": label, "energy": energy, "pdos": pdos, "occupation": occupation})
    top_series = _summarize_pdos_rows(rows, fermi=fermi)
    return {"rows": rows, "fermi_if_present": fermi, "series_labels": series_labels, **top_series}


def parse_cp2k_cartesian_eigs(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {
            "rows": [],
            "mode_count": 0,
            "imaginary_mode_count": 0,
            "quasi_zero_mode_count": 0,
            "max_frequency_cm-1": None,
        }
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
            row = {"mode_index": int(parts[0]), "frequency_cm-1": frequency}
            if len(parts) >= 3:
                ir = _safe_float(parts[2])
                if ir is not None:
                    row["ir_intensity_km_mol"] = ir
            if len(parts) >= 4:
                raman = _safe_float(parts[3])
                if raman is not None:
                    row["raman_intensity_a4_amu"] = raman
            rows.append(row)
    freqs = [float(row["frequency_cm-1"]) for row in rows if row.get("frequency_cm-1") is not None]
    return {
        "rows": rows,
        "mode_count": len(rows),
        "imaginary_mode_count": sum(1 for item in freqs if item < -10.0),
        "quasi_zero_mode_count": sum(1 for item in freqs if abs(item) <= 50.0),
        "max_frequency_cm-1": max(freqs) if freqs else None,
    }


def parse_cp2k_molden_vib(paths: list[Path], **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return {"exists": False, "mode_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    mode_count = len(re.findall(r"^\s*vibration\s+\d+\s*$", text, flags=re.IGNORECASE | re.MULTILINE))
    return {
        "exists": True,
        "mode_count": mode_count,
        "line_count": len(text.splitlines()),
    }


def parse_cp2k_vibrational_text(paths: list[Path], *, max_scf: int | None = None, eps_scf: float | None = None, **_: Any) -> dict[str, Any]:
    path = _first_existing_path(paths)
    if path is None:
        return _empty_vibrational_payload()
    text = path.read_text(encoding="utf-8", errors="replace")
    reference_block, displacement_blocks = _split_vibrational_output_blocks(text)
    displacement_rows = [
        _summarize_vibrational_displacement(block, max_scf=max_scf, eps_scf=eps_scf)
        for block in displacement_blocks
    ]
    displacement_rows = [item for item in displacement_rows if item]
    frequency_rows = _extract_vibrational_frequency_rows(text)
    asymmetry_rows = _summarize_vibrational_energy_asymmetry(
        displacement_rows,
        reference_energy_au=_last_regex_float(
            reference_block,
            r"ENERGY\|\s+Total FORCE_EVAL.*?([+-]?\d+(?:\.\d+)?(?:[EeDd][+-]?\d+)?)",
        ),
    )
    thermodynamics = _extract_vibrational_thermodynamics(text)
    initial_max_force = _first_regex_float(
        text,
        r"Max\.\s+gradient\s*=\s*([+-]?\d+(?:\.\d+)?(?:[EeDd][+-]?\d+)?)",
    )
    dx_values = [abs(float(item["displacement_bohr"])) for item in displacement_rows if item.get("displacement_bohr") is not None]
    scf_counts = [int(item["scf_iterations"]) for item in displacement_rows if _safe_int(item.get("scf_iterations")) > 0]
    scf_mean = statistics.mean(scf_counts) if scf_counts else None
    scf_std = statistics.pstdev(scf_counts) if len(scf_counts) >= 2 else 0.0 if scf_counts else None
    scf_threshold = (scf_mean + 3.0 * scf_std) if scf_mean is not None and scf_std is not None else None
    scf_iteration_outliers = [
        {
            "replica_nr": int(item["replica_nr"]),
            "atom_index": int(item["atom_index"]),
            "direction_index": int(item["direction_index"]),
            "displacement_sign": str(item.get("displacement_sign") or ""),
            "scf_iterations": int(item["scf_iterations"]),
        }
        for item in displacement_rows
        if scf_threshold is not None and _safe_int(item.get("scf_iterations")) > scf_threshold
    ]
    freq_summary = _summarize_vibrational_frequency_rows(frequency_rows)
    completed_displacements = sum(1 for item in displacement_rows if item.get("scf_status") is not None)
    failed_rows = [item for item in displacement_rows if item.get("scf_status") == "not_converged"]
    return {
        "success_found": "PROGRAM ENDED AT" in text,
        "displacement_rows": displacement_rows,
        "displacement_count": len(displacement_rows),
        "completed_displacements": completed_displacements,
        "unique_displacement_atom_count": len({int(item["atom_index"]) for item in displacement_rows if item.get("atom_index") is not None}),
        "reference_energy_au": _last_regex_float(
            reference_block,
            r"ENERGY\|\s+Total FORCE_EVAL.*?([+-]?\d+(?:\.\d+)?(?:[EeDd][+-]?\d+)?)",
        ),
        "initial_max_force": initial_max_force,
        "dx_bohr_min": min(dx_values) if dx_values else None,
        "dx_bohr_max": max(dx_values) if dx_values else None,
        "dx_bohr_representative": statistics.median(dx_values) if dx_values else None,
        "failed_displacements": [
            {
                "replica_nr": int(item["replica_nr"]),
                "atom_index": int(item["atom_index"]),
                "direction_index": int(item["direction_index"]),
                "displacement_sign": str(item.get("displacement_sign") or ""),
            }
            for item in failed_rows
        ],
        "failed_displacement_count": len(failed_rows),
        "scf_iteration_mean": scf_mean,
        "scf_iteration_std": scf_std,
        "scf_iteration_outliers": scf_iteration_outliers,
        "frequency_rows": frequency_rows,
        **freq_summary,
        "energy_asymmetry_rows": asymmetry_rows,
        "severe_energy_asymmetry_count": sum(1 for item in asymmetry_rows if (item.get("asymmetry") or 0.0) > 0.3),
        "mild_energy_asymmetry_count": sum(1 for item in asymmetry_rows if 0.1 < float(item.get("asymmetry") or 0.0) <= 0.3),
        **thermodynamics,
    }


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
    "cp2k_molden_vib": parse_cp2k_molden_vib,
    "cp2k_cartesian_eigs": parse_cp2k_cartesian_eigs,
    "cp2k_vibrational_text": parse_cp2k_vibrational_text,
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


def _linear_slope(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    mean_x = statistics.mean(xs)
    mean_y = statistics.mean(ys)
    denom = sum((item - mean_x) ** 2 for item in xs)
    if denom == 0:
        return None
    numer = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    return numer / denom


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


def _extract_cp2k_scf_cycles(text: str, *, eps_scf: float | None = None) -> list[dict[str, Any]]:
    cycles: list[dict[str, Any]] = []
    current_step = 0
    active: dict[str, Any] | None = None
    cycle_index = 0
    for raw_line in text.splitlines():
        if step_match := re.search(
            r"(?:Informations at step\s*=\s*|OPTIMIZATION STEP:\s*|CELL OPTIMIZATION STEP\s*[:=]\s*|STEP NUMBER\s+)(\d+)",
            raw_line,
            flags=re.IGNORECASE,
        ):
            current_step = int(step_match.group(1))
        stripped = raw_line.rstrip()
        upper = stripped.upper()
        if "SCF WAVEFUNCTION OPTIMIZATION" in upper:
            if active and (active.get("iterations") or active.get("reported_steps") is not None):
                cycles.append(_finalize_cp2k_scf_cycle(active, eps_scf=eps_scf))
            cycle_index += 1
            active = {
                "cycle_index": cycle_index,
                "step_index": current_step or cycle_index,
                "iterations": [],
                "reported_steps": None,
                "converged": None,
            }
            continue
        iteration = _parse_cp2k_scf_iteration_line(stripped)
        if iteration is not None:
            if active is None:
                cycle_index += 1
                active = {
                    "cycle_index": cycle_index,
                    "step_index": current_step or cycle_index,
                    "iterations": [],
                    "reported_steps": None,
                    "converged": None,
                }
            active["iterations"].append(iteration)
            continue
        if converged_match := re.search(
            r"SCF run converged(?: in\s+(\d+)\s+steps)?",
            stripped,
            flags=re.IGNORECASE,
        ):
            if active is None:
                cycle_index += 1
                active = {
                    "cycle_index": cycle_index,
                    "step_index": current_step or cycle_index,
                    "iterations": [],
                    "reported_steps": None,
                    "converged": None,
                }
            reported_steps = _safe_int(converged_match.group(1))
            active["reported_steps"] = reported_steps if reported_steps > 0 else None
            active["converged"] = True
            cycles.append(_finalize_cp2k_scf_cycle(active, eps_scf=eps_scf))
            active = None
            continue
        if not_converged_match := re.search(
            r"SCF run NOT converged(?: after)?(?:\s+(\d+)\s+steps)?",
            stripped,
            flags=re.IGNORECASE,
        ):
            if active is None:
                cycle_index += 1
                active = {
                    "cycle_index": cycle_index,
                    "step_index": current_step or cycle_index,
                    "iterations": [],
                    "reported_steps": None,
                    "converged": None,
                }
            reported_steps = _safe_int(not_converged_match.group(1))
            active["reported_steps"] = reported_steps if reported_steps > 0 else None
            active["converged"] = False
            cycles.append(_finalize_cp2k_scf_cycle(active, eps_scf=eps_scf))
            active = None
    if active and (active.get("iterations") or active.get("reported_steps") is not None):
        cycles.append(_finalize_cp2k_scf_cycle(active, eps_scf=eps_scf))
    return cycles


def _parse_cp2k_scf_iteration_line(line: str) -> dict[str, Any] | None:
    stripped = line.strip()
    if not stripped:
        return None
    parts = stripped.split()
    if len(parts) < 6 or not parts[0].lstrip("+-").isdigit():
        return None
    numeric_tail: list[float] = []
    tail_start = len(parts)
    for index in range(len(parts) - 1, 0, -1):
        value = _safe_float(parts[index])
        if value is None:
            break
        numeric_tail.append(float(value))
        tail_start = index
    if len(numeric_tail) < 4 or tail_start <= 1:
        return None
    method = " ".join(parts[1:tail_start]).strip()
    if not method or not re.search(r"[A-Za-z]", method):
        return None
    numeric_tail.reverse()
    return {
        "iteration": int(parts[0]),
        "method": method,
        "density_change": numeric_tail[-2],
        "energy": numeric_tail[-1],
    }


def _finalize_cp2k_scf_cycle(raw: dict[str, Any], *, eps_scf: float | None = None) -> dict[str, Any]:
    iterations = list(raw.get("iterations") or [])
    energies = [float(item["energy"]) for item in iterations if item.get("energy") is not None]
    density_changes = [float(item["density_change"]) for item in iterations if item.get("density_change") is not None]
    energy_diffs = [curr - prev for prev, curr in zip(energies, energies[1:])]
    mode = _classify_cp2k_scf_mode(energy_diffs, converged=bool(raw.get("converged")), eps_scf=eps_scf)
    reported_steps = raw.get("reported_steps")
    return {
        "cycle_index": int(raw.get("cycle_index") or 0),
        "step_index": int(raw.get("step_index") or 0),
        "converged": bool(raw.get("converged")) if raw.get("converged") is not None else None,
        "iterations_count": int(reported_steps if reported_steps is not None else len(iterations)),
        "iteration_rows": iterations,
        "final_energy": energies[-1] if energies else None,
        "final_density_change": density_changes[-1] if density_changes else None,
        "last_energy_delta": energy_diffs[-1] if energy_diffs else None,
        "mode": mode,
    }


def _classify_cp2k_scf_mode(
    energy_diffs: list[float],
    *,
    converged: bool,
    eps_scf: float | None,
) -> str | None:
    finite = [float(item) for item in energy_diffs if item is not None]
    if not finite:
        return None
    has_pos = any(item > 0 for item in finite)
    has_neg = any(item < 0 for item in finite)
    if has_neg and not has_pos:
        recent = finite[-5:] if len(finite) >= 5 else finite
        avg_abs = statistics.mean(abs(item) for item in recent) if recent else 0.0
        if eps_scf is not None and eps_scf > 0 and avg_abs > eps_scf * 10.0:
            return "monotonic_slow"
        return "monotonic"
    if has_pos and has_neg:
        return "oscillatory_converged" if converged else "oscillatory_unconverged"
    return "flat"


def _summarize_scf_cycles(cycles: list[dict[str, Any]]) -> dict[str, Any]:
    counts = [int(item["iterations_count"]) for item in cycles if _safe_int(item.get("iterations_count")) > 0]
    mean_count = statistics.mean(counts) if counts else None
    std_count = statistics.pstdev(counts) if len(counts) >= 2 else 0.0 if counts else None
    outlier_steps: list[int] = []
    threshold = None
    if mean_count is not None and std_count is not None:
        threshold = mean_count + 3.0 * std_count
        outlier_steps = [
            int(item["step_index"])
            for item in cycles
            if _safe_float(item.get("iterations_count")) is not None and float(item["iterations_count"]) > threshold
        ]
    mode_counts: dict[str, int] = {}
    for item in cycles:
        mode = str(item.get("mode") or "").strip()
        if mode:
            mode_counts[mode] = mode_counts.get(mode, 0) + 1
    last = cycles[-1] if cycles else {}
    late_rise = _summarize_scf_late_rise(cycles)
    return {
        "scf_cycle_count": len(cycles),
        "scf_not_converged_count": sum(1 for item in cycles if item.get("converged") is False),
        "scf_not_converged_steps": [int(item["step_index"]) for item in cycles if item.get("converged") is False],
        "scf_iteration_mean": mean_count,
        "scf_iteration_std": std_count,
        "scf_iteration_outlier_count": len(outlier_steps),
        "scf_iteration_outlier_steps": outlier_steps,
        "scf_mode_counts": mode_counts,
        "last_scf_mode": last.get("mode"),
        "last_scf_density_change": last.get("final_density_change"),
        "last_scf_energy": last.get("final_energy"),
        "last_scf_energy_delta": last.get("last_energy_delta"),
        **late_rise,
    }


def _summarize_scf_late_rise(cycles: list[dict[str, Any]]) -> dict[str, Any]:
    counts = [int(item["iterations_count"]) for item in cycles if _safe_int(item.get("iterations_count")) > 0]
    if len(counts) < 6:
        return {
            "scf_late_rise_detected": False,
            "scf_late_rise_start_step": None,
            "scf_late_rise_baseline_mean": None,
            "scf_late_rise_late_mean": None,
            "scf_late_iteration_slope": None,
        }
    window = max(2, len(counts) // 3)
    early = counts[:window]
    middle = counts[window:-window]
    late = counts[-window:]
    baseline = middle if len(middle) >= 2 else early
    baseline_mean = statistics.mean(baseline)
    late_mean = statistics.mean(late)
    late_slope = _linear_slope(list(range(len(late))), [float(item) for item in late])
    overall_std = statistics.pstdev(counts) if len(counts) >= 2 else 0.0
    detected = bool(
        late_slope is not None
        and late_slope > 0.3
        and late_mean > baseline_mean * 1.2
        and late_mean > baseline_mean + max(1.0, overall_std)
    )
    return {
        "scf_late_rise_detected": detected,
        "scf_late_rise_start_step": int(cycles[-window].get("step_index") or 0) if detected else None,
        "scf_late_rise_baseline_mean": baseline_mean,
        "scf_late_rise_late_mean": late_mean,
        "scf_late_iteration_slope": late_slope,
    }


def _extract_cp2k_optimization_steps(text: str) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    rms_flag_context: str | None = None
    for raw_line in text.splitlines():
        if header_match := re.search(r"Informations at step\s*=\s*(\d+)", raw_line, flags=re.IGNORECASE):
            if current is not None:
                steps.append(current)
            current = {"step_number": int(header_match.group(1))}
            rms_flag_context = None
            continue
        if current is None:
            continue
        line = raw_line.strip()
        if not line:
            continue
        value = _extract_rhs_float(line, "Total Energy")
        if value is not None:
            current["total_energy"] = value
            continue
        value = _extract_rhs_float(line, "Real energy change")
        if value is not None:
            current["energy_change"] = value
            continue
        value = _extract_rhs_float(line, "Used time")
        if value is not None:
            current["wall_time"] = value
            continue
        value = _extract_rhs_float(line, "Max. step size")
        if value is not None:
            current["max_displacement"] = value
            rms_flag_context = None
            continue
        value = _extract_rhs_float(line, "RMS step size")
        if value is not None:
            current["rms_displacement"] = value
            rms_flag_context = "disp"
            continue
        value = _extract_rhs_float(line, "Max. gradient")
        if value is not None:
            current["max_gradient"] = value
            rms_flag_context = None
            continue
        value = _extract_rhs_float(line, "RMS gradient")
        if value is not None:
            current["rms_gradient"] = value
            rms_flag_context = "grad"
            continue
        value = _extract_rhs_float(line, "Max. pressure change")
        if value is not None:
            current["stress_or_pressure"] = value
            rms_flag_context = None
            continue
        value = _extract_rhs_float(line, "Conv. limit for step")
        if value is not None:
            current["max_displacement_limit"] = value
            continue
        value = _extract_rhs_float(line, "Conv. limit for grad")
        if value is not None:
            current["max_gradient_limit"] = value
            continue
        value = _extract_rhs_float(line, "Conv. limit for pres")
        if value is not None:
            current["stress_or_pressure_limit"] = value
            continue
        value = _extract_rhs_float(line, "Conv. limit for RMS")
        if value is not None:
            if rms_flag_context == "disp":
                current["rms_displacement_limit"] = value
            elif rms_flag_context == "grad":
                current["rms_gradient_limit"] = value
            continue
        flag = _extract_rhs_flag(line, "Convergence in step")
        if flag is not None:
            current["max_displacement_converged"] = flag
            continue
        flag = _extract_rhs_flag(line, "Convergence in grad")
        if flag is not None:
            current["max_gradient_converged"] = flag
            continue
        flag = _extract_rhs_flag(line, "Convergence in press")
        if flag is not None:
            current["stress_or_pressure_converged"] = flag
            continue
        flag = _extract_rhs_flag(line, "Convergence in RMS")
        if flag is not None:
            if rms_flag_context == "disp":
                current["rms_displacement_converged"] = flag
            elif rms_flag_context == "grad":
                current["rms_gradient_converged"] = flag
            continue
    if current is not None:
        steps.append(current)
    return steps


def _summarize_optimization_steps(steps: list[dict[str, Any]]) -> dict[str, Any]:
    latest = steps[-1] if steps else {}
    latest_all_converged = None
    if latest:
        flags = [
            latest.get("max_displacement_converged"),
            latest.get("rms_displacement_converged"),
            latest.get("max_gradient_converged"),
            latest.get("rms_gradient_converged"),
        ]
        finite_flags = [item for item in flags if item is not None]
        if finite_flags:
            latest_all_converged = all(bool(item) for item in finite_flags)
            if latest.get("stress_or_pressure_converged") is not None:
                latest_all_converged = latest_all_converged and bool(latest.get("stress_or_pressure_converged"))
    return {
        "optimization_step_count": len(steps),
        "optimization_latest_step": latest.get("step_number"),
        "optimization_latest_all_converged": latest_all_converged,
        "optimization_latest_energy": latest.get("total_energy"),
        "optimization_latest_energy_change": latest.get("energy_change"),
        "optimization_latest_max_displacement": latest.get("max_displacement"),
        "optimization_latest_rms_displacement": latest.get("rms_displacement"),
        "optimization_latest_max_gradient": latest.get("max_gradient"),
        "optimization_latest_rms_gradient": latest.get("rms_gradient"),
        "optimization_latest_stress_or_pressure": latest.get("stress_or_pressure"),
        "optimization_latest_max_displacement_converged": latest.get("max_displacement_converged"),
        "optimization_latest_rms_displacement_converged": latest.get("rms_displacement_converged"),
        "optimization_latest_max_gradient_converged": latest.get("max_gradient_converged"),
        "optimization_latest_rms_gradient_converged": latest.get("rms_gradient_converged"),
        "optimization_latest_stress_or_pressure_converged": latest.get("stress_or_pressure_converged"),
    }


def _extract_rhs_float(line: str, label: str) -> float | None:
    match = re.search(
        rf"^\s*{re.escape(label)}\s*=\s*([+-]?\d+(?:\.\d+)?(?:[EeDd][+-]?\d+)?)\s*$",
        line,
        flags=re.IGNORECASE,
    )
    return _safe_float(match.group(1)) if match else None


def _extract_rhs_flag(line: str, label: str) -> bool | None:
    match = re.search(rf"^\s*{re.escape(label)}\s*=\s*(YES|NO)\s*$", line, flags=re.IGNORECASE)
    if not match:
        return None
    return match.group(1).upper() == "YES"


def _extract_cp2k_band_rows(text: str) -> list[dict[str, Any]]:
    simple_rows: list[dict[str, Any]] = []
    kpoint_rows: list[dict[str, Any]] = []
    current_kpoint: int | None = None
    current_label: str | None = None
    band_index = 0
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            continue
        if kpoint_match := re.match(
            r"^KPOINT\s+(\d+)\s+[+-]?\d+(?:\.\d+)?\s+[+-]?\d+(?:\.\d+)?\s+[+-]?\d+(?:\.\d+)?(?:\s+(.+))?$",
            stripped,
            flags=re.IGNORECASE,
        ):
            current_kpoint = int(kpoint_match.group(1))
            current_label = (kpoint_match.group(2) or "").strip() or None
            band_index = 0
            continue
        if current_kpoint is not None:
            numeric = [_safe_float(item) for item in stripped.split()]
            finite = [float(item) for item in numeric if item is not None]
            if finite:
                for value in finite:
                    band_index += 1
                    kpoint_rows.append(
                        {
                            "kpoint_index": current_kpoint,
                            "band_index": band_index,
                            "energy": value,
                            "kpoint_label": current_label,
                        }
                    )
                continue
        parts = stripped.split()
        if len(parts) >= 3 and parts[1].lstrip("+-").isdigit():
            kdist = _safe_float(parts[0])
            band = _safe_int(parts[1])
            energy = _safe_float(parts[2])
            if kdist is not None and band > 0 and energy is not None:
                simple_rows.append(
                    {
                        "kpath_distance": kdist,
                        "band_index": band,
                        "energy": energy,
                        "kpoint_index": None,
                        "kpoint_label": None,
                    }
                )
    return kpoint_rows or simple_rows


def _summarize_band_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {
            "kpoint_count": 0,
            "band_count": 0,
            "vbm": None,
            "cbm": None,
            "band_gap": None,
            "gap_kind": None,
            "flat_band_count": 0,
            "flat_band_near_fermi_count": 0,
            "continuity_issue_count": 0,
            "max_neighbor_jump": None,
        }
    occupied = [float(item["energy"]) for item in rows if _safe_float(item.get("energy")) is not None and float(item["energy"]) <= 0.0]
    unoccupied = [float(item["energy"]) for item in rows if _safe_float(item.get("energy")) is not None and float(item["energy"]) >= 0.0]
    vbm = max(occupied) if occupied else None
    cbm = min(unoccupied) if unoccupied else None
    band_gap = (cbm - vbm) if vbm is not None and cbm is not None else None
    energy_by_band: dict[int, list[float]] = {}
    positions_by_band: dict[int, list[float]] = {}
    vbm_kpoint = None
    cbm_kpoint = None
    for item in rows:
        band = _safe_int(item.get("band_index"))
        energy = _safe_float(item.get("energy"))
        if band <= 0 or energy is None:
            continue
        energy_by_band.setdefault(band, []).append(float(energy))
        position = _safe_float(item.get("kpath_distance"))
        if position is None:
            position = float(_safe_int(item.get("kpoint_index")))
        positions_by_band.setdefault(band, []).append(position)
        if vbm is not None and abs(float(energy) - vbm) <= 1e-12:
            vbm_kpoint = item.get("kpoint_index")
        if cbm is not None and abs(float(energy) - cbm) <= 1e-12:
            cbm_kpoint = item.get("kpoint_index")
    flat_band_count = 0
    flat_band_near_fermi_count = 0
    continuity_issue_count = 0
    max_neighbor_jump = None
    for band, energies in energy_by_band.items():
        if not energies:
            continue
        bandwidth = max(energies) - min(energies)
        if bandwidth < 0.001:
            flat_band_count += 1
            if min(abs(item) for item in energies) < 0.5:
                flat_band_near_fermi_count += 1
        diffs = [abs(curr - prev) for prev, curr in zip(energies, energies[1:])]
        if diffs:
            band_jump = max(diffs)
            max_neighbor_jump = band_jump if max_neighbor_jump is None else max(max_neighbor_jump, band_jump)
            continuity_issue_count += sum(1 for item in diffs if item > 0.5)
    return {
        "kpoint_count": len({item.get("kpoint_index") for item in rows if item.get("kpoint_index") is not None})
        or len({item.get("kpath_distance") for item in rows if item.get("kpath_distance") is not None}),
        "band_count": len(energy_by_band),
        "vbm": vbm,
        "cbm": cbm,
        "band_gap": band_gap,
        "gap_kind": (
            "direct"
            if band_gap is not None and vbm_kpoint is not None and cbm_kpoint is not None and vbm_kpoint == cbm_kpoint
            else ("indirect" if band_gap is not None else None)
        ),
        "flat_band_count": flat_band_count,
        "flat_band_near_fermi_count": flat_band_near_fermi_count,
        "continuity_issue_count": continuity_issue_count,
        "max_neighbor_jump": max_neighbor_jump,
    }


def _summarize_dos_rows(rows: list[dict[str, Any]], *, fermi: float | None) -> dict[str, Any]:
    if not rows:
        return {"dos_at_fermi": None, "roughness_ratio": None, "occupied_energy_max": None}
    reference = fermi if fermi is not None else 0.0
    closest = min(rows, key=lambda item: abs(float(item["energy"]) - reference))
    finite_dos = [float(item["dos"]) for item in rows if _safe_float(item.get("dos")) is not None]
    jump_count = 0
    comparable = 0
    for previous, current in zip(finite_dos, finite_dos[1:]):
        if previous <= 1.0e-8 or current <= 1.0e-8:
            continue
        comparable += 1
        ratio = current / previous
        if ratio > 2.0 or ratio < 0.5:
            jump_count += 1
    occupied = [
        float(item["energy"])
        for item in rows
        if _safe_float(item.get("occupation")) is not None and float(item["occupation"]) > 0.0
    ]
    return {
        "dos_at_fermi": _safe_float(closest.get("dos")),
        "roughness_ratio": (jump_count / comparable) if comparable > 0 else None,
        "occupied_energy_max": max(occupied) if occupied else None,
    }


def _summarize_pdos_rows(rows: list[dict[str, Any]], *, fermi: float | None) -> dict[str, Any]:
    if not rows:
        return {"top_pdos_series_near_fermi": []}
    reference = fermi if fermi is not None else 0.0
    window = 0.5
    totals: dict[str, float] = {}
    for item in rows:
        energy = _safe_float(item.get("energy"))
        pdos = _safe_float(item.get("pdos"))
        label = str(item.get("series_label") or "").strip()
        if energy is None or pdos is None or not label or abs(energy - reference) > window:
            continue
        totals[label] = totals.get(label, 0.0) + float(pdos)
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)
    return {
        "top_pdos_series_near_fermi": [
            {"series_label": label, "weight": weight}
            for label, weight in ranked[:5]
        ]
    }


def _split_vibrational_output_blocks(text: str) -> tuple[str, list[dict[str, Any]]]:
    markers = list(
        re.finditer(
            r"^\s*VIB\|\s+REPLICA Nr\.\s+(\d+)\s+ATOM\s+(\d+)\s+DIR\s+(\d+)\s+DISPLACEMENT\s+([+-]?\d+(?:\.\d+)?)",
            text,
            flags=re.IGNORECASE | re.MULTILINE,
        )
    )
    if not markers:
        return text, []
    reference_block = text[: markers[0].start()]
    blocks: list[dict[str, Any]] = []
    for index, match in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        direction_index = int(match.group(3))
        displacement_bohr = _safe_float(match.group(4))
        blocks.append(
            {
                "replica_nr": int(match.group(1)),
                "atom_index": int(match.group(2)),
                "direction_index": direction_index,
                "direction_label": {1: "x", 2: "y", 3: "z"}.get(direction_index, str(direction_index)),
                "displacement_bohr": displacement_bohr,
                "displacement_sign": "+" if displacement_bohr is not None and displacement_bohr >= 0 else "-",
                "segment": text[match.end() : end],
            }
        )
    return reference_block, blocks


def _summarize_vibrational_displacement(
    block: dict[str, Any],
    *,
    max_scf: int | None,
    eps_scf: float | None,
) -> dict[str, Any]:
    segment = str(block.get("segment") or "")
    scf_cycles = _extract_cp2k_scf_cycles(segment, eps_scf=eps_scf)
    scf_summary = _summarize_scf_cycles(scf_cycles)
    last_status = "running"
    if _last_regex_end(segment, r"SCF run NOT converged") > _last_regex_end(segment, r"SCF run converged"):
        last_status = "not_converged"
    elif _last_regex_end(segment, r"SCF run converged") >= 0:
        last_status = "converged"
    last_steps = _last_regex_int(segment, r"SCF run converged(?: in\s+(\d+)\s+steps)?")
    if last_steps is None:
        last_steps = _last_regex_int(segment, r"SCF run NOT converged(?: after)?(?:\s+(\d+)\s+steps)?")
    total_energy_au = _last_regex_float(
        segment,
        r"ENERGY\|\s+Total FORCE_EVAL.*?([+-]?\d+(?:\.\d+)?(?:[EeDd][+-]?\d+)?)",
    )
    if total_energy_au is None and scf_cycles:
        total_energy_au = _safe_float(scf_cycles[-1].get("final_energy"))
    if last_steps is None and scf_cycles:
        last_steps = _safe_int(scf_cycles[-1].get("iterations_count"))
    return {
        "replica_nr": int(block.get("replica_nr") or 0),
        "atom_index": int(block.get("atom_index") or 0),
        "direction_index": int(block.get("direction_index") or 0),
        "direction_label": block.get("direction_label"),
        "displacement_bohr": block.get("displacement_bohr"),
        "displacement_sign": block.get("displacement_sign"),
        "scf_status": last_status,
        "scf_converged": last_status == "converged",
        "scf_iterations": last_steps or _safe_int(scf_summary.get("last_scf_iterations")) or None,
        "total_energy_au": total_energy_au,
    }


def _extract_vibrational_frequency_rows(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw_line in text.splitlines():
        match = re.match(
            r"^\s*VIB\|\s+(\d+)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s*$",
            raw_line,
            flags=re.IGNORECASE,
        )
        if not match:
            continue
        rows.append(
            {
                "mode_index": int(match.group(1)),
                "frequency_cm-1": _safe_float(match.group(2)),
                "ir_intensity_km_mol": _safe_float(match.group(3)),
                "raman_intensity_a4_amu": _safe_float(match.group(4)),
            }
        )
    return rows


def _summarize_vibrational_frequency_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    freqs = [float(item["frequency_cm-1"]) for item in rows if item.get("frequency_cm-1") is not None]
    irs = [float(item["ir_intensity_km_mol"]) for item in rows if item.get("ir_intensity_km_mol") is not None]
    ramans = [float(item["raman_intensity_a4_amu"]) for item in rows if item.get("raman_intensity_a4_amu") is not None]
    return {
        "frequency_count": len(rows),
        "imaginary_mode_count": sum(1 for item in freqs if item < -10.0),
        "quasi_zero_mode_count": sum(1 for item in freqs if abs(item) <= 50.0),
        "large_imaginary_mode_count": sum(1 for item in freqs if item < -150.0),
        "small_imaginary_mode_count": sum(1 for item in freqs if -150.0 <= item < -50.0),
        "max_frequency_cm-1": max(freqs) if freqs else None,
        "min_frequency_cm-1": min(freqs) if freqs else None,
        "all_ir_zero": bool(rows) and all(abs(item) <= 1.0e-12 for item in irs),
        "all_raman_zero": bool(rows) and all(abs(item) <= 1.0e-12 for item in ramans),
        "negative_intensity_count": sum(1 for item in irs + ramans if item < 0.0),
        "zero_mode_nonzero_ir_count": sum(
            1
            for item in rows
            if abs(_safe_float(item.get("frequency_cm-1")) or 0.0) <= 50.0
            and (_safe_float(item.get("ir_intensity_km_mol")) or 0.0) > 1.0
        ),
    }


def _summarize_vibrational_energy_asymmetry(
    displacement_rows: list[dict[str, Any]],
    *,
    reference_energy_au: float | None,
) -> list[dict[str, Any]]:
    grouped: dict[tuple[int, int], dict[str, dict[str, Any]]] = {}
    for item in displacement_rows:
        atom = _safe_int(item.get("atom_index"))
        direction = _safe_int(item.get("direction_index"))
        sign = str(item.get("displacement_sign") or "").strip()
        if atom <= 0 or direction <= 0 or sign not in {"+", "-"}:
            continue
        grouped.setdefault((atom, direction), {})[sign] = dict(item)
    rows: list[dict[str, Any]] = []
    for (atom, direction), pair in sorted(grouped.items()):
        plus = pair.get("+")
        minus = pair.get("-")
        if not plus or not minus:
            continue
        e_plus = _safe_float(plus.get("total_energy_au"))
        e_minus = _safe_float(minus.get("total_energy_au"))
        if e_plus is None or e_minus is None or reference_energy_au is None:
            continue
        asymmetry = abs(e_plus - e_minus) / (abs(e_plus - reference_energy_au) + abs(e_minus - reference_energy_au) + 1.0e-10)
        rows.append(
            {
                "atom_index": atom,
                "direction_index": direction,
                "direction_label": plus.get("direction_label") or minus.get("direction_label"),
                "energy_plus_au": e_plus,
                "energy_minus_au": e_minus,
                "asymmetry": asymmetry,
            }
        )
    return rows


def _extract_vibrational_thermodynamics(text: str) -> dict[str, Any]:
    return {
        "zero_point_energy_kj_mol": _last_regex_float(
            text,
            r"VIB\|\s+Zero point energy \(kJ/mol\)\s*=\s*([+-]?\d+(?:\.\d+)?)",
        ),
        "entropy_j_mol_k": _last_regex_float(
            text,
            r"VIB\|\s+Entropy \(J/mol/K\)\s*=\s*([+-]?\d+(?:\.\d+)?)",
        ),
        "enthalpy_kj_mol": _last_regex_float(
            text,
            r"VIB\|\s+Enthalpy \(kJ/mol\)\s*=\s*([+-]?\d+(?:\.\d+)?)",
        ),
        "gibbs_free_energy_kj_mol": _last_regex_float(
            text,
            r"VIB\|\s+Gibbs free energy \(kJ/mol\)\s*=\s*([+-]?\d+(?:\.\d+)?)",
        ),
    }


def _empty_vibrational_payload() -> dict[str, Any]:
    return {
        "success_found": False,
        "displacement_rows": [],
        "displacement_count": 0,
        "completed_displacements": 0,
        "unique_displacement_atom_count": 0,
        "reference_energy_au": None,
        "initial_max_force": None,
        "dx_bohr_min": None,
        "dx_bohr_max": None,
        "dx_bohr_representative": None,
        "failed_displacements": [],
        "failed_displacement_count": 0,
        "scf_iteration_mean": None,
        "scf_iteration_std": None,
        "scf_iteration_outliers": [],
        "frequency_rows": [],
        "frequency_count": 0,
        "imaginary_mode_count": 0,
        "quasi_zero_mode_count": 0,
        "large_imaginary_mode_count": 0,
        "small_imaginary_mode_count": 0,
        "max_frequency_cm-1": None,
        "min_frequency_cm-1": None,
        "all_ir_zero": False,
        "all_raman_zero": False,
        "negative_intensity_count": 0,
        "zero_mode_nonzero_ir_count": 0,
        "energy_asymmetry_rows": [],
        "severe_energy_asymmetry_count": 0,
        "mild_energy_asymmetry_count": 0,
        "zero_point_energy_kj_mol": None,
        "entropy_j_mol_k": None,
        "enthalpy_kj_mol": None,
        "gibbs_free_energy_kj_mol": None,
    }


def _safe_int(value: Any) -> int:
    try:
        return int(float(str(value)))
    except Exception:
        return 0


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
    captured = matches[-1].group(1)
    if captured is None or not str(captured).strip():
        return None
    return _safe_int(captured)


def _last_regex_float(text: str, pattern: str) -> float | None:
    matches = list(re.finditer(pattern, text, flags=re.IGNORECASE))
    if not matches:
        return None
    return _safe_float(matches[-1].group(1))


def _first_regex_float(text: str, pattern: str) -> float | None:
    matches = list(re.finditer(pattern, text, flags=re.IGNORECASE))
    if not matches:
        return None
    return _safe_float(matches[0].group(1))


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
        "inner_loop_max_hit_count": 0,
        "last_inner_loop_max_steps": None,
        "final_total_energy_au": None,
        "scf_cycles": [],
        "scf_cycle_count": 0,
        "scf_not_converged_count": 0,
        "scf_not_converged_steps": [],
        "scf_iteration_mean": None,
        "scf_iteration_std": None,
        "scf_iteration_outlier_count": 0,
        "scf_iteration_outlier_steps": [],
        "scf_mode_counts": {},
        "last_scf_mode": None,
        "last_scf_density_change": None,
        "last_scf_energy": None,
        "last_scf_energy_delta": None,
        "scf_late_rise_detected": False,
        "scf_late_rise_start_step": None,
        "scf_late_rise_baseline_mean": None,
        "scf_late_rise_late_mean": None,
        "scf_late_iteration_slope": None,
        "optimization_steps": [],
        "optimization_step_count": 0,
        "optimization_latest_step": None,
        "optimization_latest_all_converged": None,
        "optimization_latest_energy": None,
        "optimization_latest_energy_change": None,
        "optimization_latest_max_displacement": None,
        "optimization_latest_rms_displacement": None,
        "optimization_latest_max_gradient": None,
        "optimization_latest_rms_gradient": None,
        "optimization_latest_stress_or_pressure": None,
        "optimization_latest_max_displacement_converged": None,
        "optimization_latest_rms_displacement_converged": None,
        "optimization_latest_max_gradient_converged": None,
        "optimization_latest_rms_gradient_converged": None,
        "optimization_latest_stress_or_pressure_converged": None,
        "geo_step_if_detectable": None,
        "cell_opt_step_if_detectable": None,
        "timing_summary_if_present": None,
    }
