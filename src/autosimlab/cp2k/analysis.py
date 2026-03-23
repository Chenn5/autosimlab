from __future__ import annotations

import csv
import json
import warnings
from pathlib import Path
from typing import Any, Mapping

from .launcher import render_pack_string
from .models import AnalysisBundle, RenderContext
from .parsers import (
    parse_cp2k_cartesian_eigs,
    parse_cp2k_cell_table,
    parse_cp2k_dos_text,
    parse_cp2k_ener_table,
    parse_cp2k_pdos_text,
    parse_cp2k_stress_table,
    parse_cp2k_xyz_forces,
    parse_extxyz_multiframe,
)
from .repository import Cp2kTaskRepository
from ..system import dumps_json


class Cp2kAnalysisService:
    def __init__(self, repository: Cp2kTaskRepository) -> None:
        self.repository = repository

    def analyze(
        self,
        task_id: str,
        *,
        work_dir: str | Path,
        context: RenderContext | Mapping[str, Any],
        parsed_dir: str | Path | None = None,
        figures_dir: str | Path | None = None,
        report_dir: str | Path | None = None,
    ) -> AnalysisBundle:
        task_spec = self.repository.get_task_spec(task_id)
        payload = context.as_template_context() if isinstance(context, RenderContext) else dict(context)
        work_path = Path(work_dir).expanduser().resolve()
        parsed_path = Path(parsed_dir).expanduser().resolve() if parsed_dir else work_path / "parsed"
        figures_path = Path(figures_dir).expanduser().resolve() if figures_dir else work_path / "figures"
        report_path = Path(report_dir).expanduser().resolve() if report_dir else work_path / "report"
        parsed_path.mkdir(parents=True, exist_ok=True)
        figures_path.mkdir(parents=True, exist_ok=True)
        report_path.mkdir(parents=True, exist_ok=True)

        if task_id in {"aimd_nvt_gamma", "aimd_npt_i_gamma", "aimd_nve_gamma"}:
            data = self._analyze_aimd(task_spec.task_id, task_spec.post_analysis, work_path, payload, parsed_path, figures_path)
        elif task_id in {"geo_opt_periodic_gamma_ot", "geo_opt_crystal_kpoints", "geo_opt_slab_xy"}:
            data = self._analyze_geo_opt_family(task_spec.task_id, task_spec.post_analysis, work_path, payload, parsed_path, figures_path)
        elif task_id == "cell_opt_crystal_kpoints":
            data = self._analyze_cell_opt(task_spec.task_id, task_spec.post_analysis, work_path, payload, parsed_path, figures_path)
        elif task_id == "band_structure_kpath":
            data = self._analyze_band(task_spec.task_id, task_spec.post_analysis, work_path, payload, parsed_path, figures_path)
        elif task_id == "pdos_gamma_supercell":
            data = self._analyze_pdos(task_spec.task_id, task_spec.post_analysis, work_path, payload, parsed_path, figures_path)
        elif task_id == "vibrational_analysis_molecule":
            data = self._analyze_vibrational(task_spec.task_id, task_spec.post_analysis, work_path, payload, parsed_path, figures_path)
        else:
            raise RuntimeError(f"CP2K analysis is not implemented yet for task_id {task_id!r}")

        summary = {
            "task_id": task_id,
            "files_used": [render_pack_string(item, payload) for item in task_spec.post_analysis.files_used],
            "derived_tables": {key: str(path) for key, path in data["table_paths"].items()},
            "plots": {key: str(path) for key, path in data["plot_paths"].items()},
            "analysis_notes": list(task_spec.post_analysis.analysis_notes),
            "summary_metrics": data["summary_metrics"],
        }
        summary_path = report_path / "summary.json"
        summary_path.write_text(dumps_json(summary, pretty=True, sort_keys=True), encoding="utf-8")
        return AnalysisBundle(
            task_id=task_id,
            summary_path=summary_path,
            table_paths=data["table_paths"],
            plot_paths=data["plot_paths"],
            summary=summary,
        )

    def _analyze_aimd(
        self,
        task_id: str,
        post_analysis: Any,
        work_path: Path,
        payload: dict[str, Any],
        parsed_path: Path,
        figures_path: Path,
    ) -> dict[str, Any]:
        ener_path = work_path / render_pack_string(f"{payload['PROJECT']}.ener", payload)
        trajectory_path = work_path / render_pack_string(f"{payload['PROJECT']}-pos.extxyz", payload)
        ener = parse_cp2k_ener_table([ener_path])
        trajectory = parse_extxyz_multiframe([trajectory_path])
        cell_rows: list[dict[str, Any]] = []
        if task_id == "aimd_npt_i_gamma":
            cell_path = work_path / render_pack_string(f"{payload['PROJECT']}-cell.dat", payload)
            cell_rows = _parse_cell_rows(cell_path)
        rows = list(ener.get("rows") or [])

        table_paths = {
            "temperature_vs_time": _write_csv(
                parsed_path / "temperature_vs_time.csv",
                ["md_step", "time_fs", "temperature_K"],
                (
                    {"md_step": int(row["md_step"]), "time_fs": row["time_fs"], "temperature_K": row["temperature_K"]}
                    for row in rows
                ),
            ),
            "kinetic_potential_total_energy_vs_time": _write_csv(
                parsed_path / "kinetic_potential_total_energy_vs_time.csv",
                ["md_step", "time_fs", "kinetic_energy", "potential_energy", "total_or_conserved_energy"],
                (
                    {
                        "md_step": int(row["md_step"]),
                        "time_fs": row["time_fs"],
                        "kinetic_energy": row["kinetic_energy"],
                        "potential_energy": row["potential_energy"],
                        "total_or_conserved_energy": row["total_or_conserved_energy"],
                    }
                    for row in rows
                ),
            ),
            "cpu_time_per_step_vs_step": _write_csv(
                parsed_path / "cpu_time_per_step_vs_step.csv",
                ["md_step", "cpu_time_per_step"],
                (
                    {"md_step": int(row["md_step"]), "cpu_time_per_step": row["cpu_time_per_step"]}
                    for row in rows
                ),
            ),
            "final_snapshot": _write_json(
                parsed_path / "final_snapshot.json",
                {
                    "last_frame": trajectory.get("last_frame"),
                    "last_cell": cell_rows[-1] if cell_rows else None,
                },
            ),
        }
        if any(item == "volume_vs_time" for item in post_analysis.derived_tables):
            table_paths["volume_vs_time"] = _write_csv(
                parsed_path / "volume_vs_time.csv",
                ["step", "volume"],
                (
                    {"step": row["step"], "volume": row["volume"]}
                    for row in cell_rows
                ),
            )

        plot_paths = {
            "temperature_vs_time": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[0].output_png, payload),
                title=post_analysis.plots[0].title,
                x=[row["time_fs"] for row in rows],
                series=[("temperature_K", [row["temperature_K"] for row in rows])],
                xlabel="time_fs",
                ylabel="temperature_K",
            ),
            "energies_vs_time": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[1].output_png, payload),
                title=post_analysis.plots[1].title,
                x=[row["time_fs"] for row in rows],
                series=[
                    ("kinetic_energy", [row["kinetic_energy"] for row in rows]),
                    ("potential_energy", [row["potential_energy"] for row in rows]),
                    ("total_or_conserved_energy", [row["total_or_conserved_energy"] for row in rows]),
                ],
                xlabel="time_fs",
                ylabel="energy",
            ),
            "cpu_time_vs_step": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[2].output_png, payload),
                title=post_analysis.plots[2].title,
                x=[int(row["md_step"]) for row in rows],
                series=[("cpu_time_per_step", [row["cpu_time_per_step"] for row in rows])],
                xlabel="md_step",
                ylabel="cpu_time_per_step",
            ),
        }
        if len(post_analysis.plots) > 3 and cell_rows:
            plot_paths["volume_vs_time"] = self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[3].output_png, payload),
                title=post_analysis.plots[3].title,
                x=[row["step"] for row in cell_rows],
                series=[("volume", [row["volume"] for row in cell_rows])],
                xlabel="time_or_step",
                ylabel="volume",
            )
        latest = rows[-1] if rows else {}
        summary_metrics = {
            "frame_count": trajectory.get("frame_count", 0),
            "md_step_count": len(rows),
            "final_temperature_K": latest.get("temperature_K"),
            "final_total_or_conserved_energy": latest.get("total_or_conserved_energy"),
            "final_volume": cell_rows[-1]["volume"] if cell_rows else None,
        }
        return {"table_paths": table_paths, "plot_paths": plot_paths, "summary_metrics": summary_metrics}

    def _analyze_geo_opt_family(
        self,
        task_id: str,
        post_analysis: Any,
        work_path: Path,
        payload: dict[str, Any],
        parsed_path: Path,
        figures_path: Path,
    ) -> dict[str, Any]:
        out_path = work_path / render_pack_string(f"{payload['PROJECT']}.out", payload)
        geo_path = _first_existing(
            sorted(work_path.glob(f"{payload['PROJECT']}*.extxyz"))
        ) or (work_path / render_pack_string(f"{payload['PROJECT']}-geo.extxyz", payload))
        forces_path = work_path / render_pack_string(f"{payload['PROJECT']}-forces.xyz", payload)
        trajectory = parse_extxyz_multiframe([geo_path])
        forces = parse_cp2k_xyz_forces([forces_path])
        energies = _parse_geo_opt_energies(out_path)
        max_force_rows = [
            {"step": index + 1, "max_force": value}
            for index, value in enumerate(forces.get("max_force_by_step") or [])
        ]
        rms_force_rows = [
            {"step": index + 1, "rms_force": value}
            for index, value in enumerate(forces.get("rms_force_by_step") or [])
        ]

        table_paths = {
            "final_structure": _write_json(parsed_path / "final_structure.json", trajectory.get("last_frame")),
            "max_force_vs_step": _write_csv(parsed_path / "max_force_vs_step.csv", ["step", "max_force"], max_force_rows),
            "rms_force_vs_step": _write_csv(parsed_path / "rms_force_vs_step.csv", ["step", "rms_force"], rms_force_rows),
            "energy_vs_step_if_out_parser_available": _write_csv(
                parsed_path / "energy_vs_step_if_out_parser_available.csv",
                ["geo_step", "total_energy_ha"],
                energies,
            ),
        }

        plot_paths = {
            "force_vs_step": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[0].output_png, payload),
                title=post_analysis.plots[0].title,
                x=[row["step"] for row in max_force_rows],
                series=[
                    ("max_force", [row["max_force"] for row in max_force_rows]),
                    ("rms_force", [row["rms_force"] for row in rms_force_rows]),
                ],
                xlabel="step",
                ylabel="force",
            ),
            "energy_vs_step": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[1].output_png, payload),
                title=post_analysis.plots[1].title,
                x=[row["geo_step"] for row in energies],
                series=[("total_energy_ha", [row["total_energy_ha"] for row in energies])],
                xlabel="geo_step",
                ylabel="total_energy_ha",
            ),
        }
        summary_metrics = {
            "frame_count": trajectory.get("frame_count", 0),
            "final_max_force": (forces.get("max_force_by_step") or [None])[-1],
            "final_rms_force": (forces.get("rms_force_by_step") or [None])[-1],
            "final_total_energy_ha": energies[-1]["total_energy_ha"] if energies else None,
        }
        return {"table_paths": table_paths, "plot_paths": plot_paths, "summary_metrics": summary_metrics}

    def _analyze_cell_opt(
        self,
        task_id: str,
        post_analysis: Any,
        work_path: Path,
        payload: dict[str, Any],
        parsed_path: Path,
        figures_path: Path,
    ) -> dict[str, Any]:
        out_path = work_path / render_pack_string(f"{payload['PROJECT']}.out", payload)
        cell_path = work_path / render_pack_string(f"{payload['PROJECT']}-cell.dat", payload)
        stress_path = work_path / render_pack_string(f"{payload['PROJECT']}-stress.dat", payload)
        forces_path = work_path / render_pack_string(f"{payload['PROJECT']}-forces.xyz", payload)
        cell = parse_cp2k_cell_table([cell_path])
        stress = parse_cp2k_stress_table([stress_path])
        forces = parse_cp2k_xyz_forces([forces_path])
        energies = _parse_geo_opt_energies(out_path)
        cell_rows = list(cell.get("rows") or [])
        stress_rows = list(stress.get("rows") or [])
        force_rows = [
            {"step": index + 1, "max_force": value, "rms_force": (forces.get("rms_force_by_step") or [None])[index]}
            for index, value in enumerate(forces.get("max_force_by_step") or [])
        ]

        table_paths = {
            "energy_vs_step_if_out_parser_available": _write_csv(
                parsed_path / "energy_vs_step_if_out_parser_available.csv",
                ["geo_step", "total_energy_ha"],
                energies,
            ),
            "volume_vs_step": _write_csv(parsed_path / "volume_vs_step.csv", ["step", "volume"], cell_rows),
            "a_b_c_alpha_beta_gamma_vs_step": _write_csv(
                parsed_path / "a_b_c_alpha_beta_gamma_vs_step.csv",
                ["step", "a", "b", "c", "alpha", "beta", "gamma", "volume"],
                cell_rows,
            ),
            "stress_or_pressure_vs_step": _write_csv(
                parsed_path / "stress_or_pressure_vs_step.csv",
                ["step", "stress_norm_or_pressure"],
                stress_rows,
            ),
            "max_force_vs_step": _write_csv(
                parsed_path / "max_force_vs_step.csv",
                ["step", "max_force", "rms_force"],
                force_rows,
            ),
        }
        plot_paths = {
            "volume_vs_step": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[0].output_png, payload),
                title=post_analysis.plots[0].title,
                x=[row["step"] for row in cell_rows],
                series=[("volume", [row["volume"] for row in cell_rows])],
                xlabel="step",
                ylabel="volume",
            ),
            "lattice_vs_step": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[1].output_png, payload),
                title=post_analysis.plots[1].title,
                x=[row["step"] for row in cell_rows],
                series=[
                    ("a", [row["a"] for row in cell_rows]),
                    ("b", [row["b"] for row in cell_rows]),
                    ("c", [row["c"] for row in cell_rows]),
                ],
                xlabel="step",
                ylabel="lattice",
            ),
            "stress_vs_step": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[2].output_png, payload),
                title=post_analysis.plots[2].title,
                x=[row["step"] for row in stress_rows],
                series=[("stress_norm_or_pressure", [row["stress_norm_or_pressure"] for row in stress_rows])],
                xlabel="step",
                ylabel="stress_or_pressure",
            ),
            "force_vs_step": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[3].output_png, payload),
                title=post_analysis.plots[3].title,
                x=[row["step"] for row in force_rows],
                series=[
                    ("max_force", [row["max_force"] for row in force_rows]),
                    ("rms_force", [row["rms_force"] for row in force_rows]),
                ],
                xlabel="step",
                ylabel="force",
            ),
        }
        summary_metrics = {
            "step_count": len(cell_rows),
            "final_volume": cell_rows[-1]["volume"] if cell_rows else None,
            "final_stress_or_pressure": stress_rows[-1]["stress_norm_or_pressure"] if stress_rows else None,
            "final_max_force": force_rows[-1]["max_force"] if force_rows else None,
        }
        return {"table_paths": table_paths, "plot_paths": plot_paths, "summary_metrics": summary_metrics}

    def _analyze_band(
        self,
        task_id: str,
        post_analysis: Any,
        work_path: Path,
        payload: dict[str, Any],
        parsed_path: Path,
        figures_path: Path,
    ) -> dict[str, Any]:
        bs_path = work_path / render_pack_string(f"{payload['PROJECT']}.bs", payload)
        bands, labels = _parse_bandstructure_rows(bs_path)
        gap_info = _band_gap_info(bands)
        table_paths = {
            "bands_by_kpath_distance": _write_csv(
                parsed_path / "bands_by_kpath_distance.csv",
                ["kpath_distance", "band_index", "energy"],
                bands,
            ),
            "high_symmetry_labels": _write_json(parsed_path / "high_symmetry_labels.json", labels),
            "vbm_cbm_and_gap_if_semiconducting": _write_json(parsed_path / "vbm_cbm_and_gap_if_semiconducting.json", gap_info),
        }
        plot_paths = {
            "band_structure": self._plot_band_structure(
                figures_path / render_pack_string(post_analysis.plots[0].output_png, payload),
                title=post_analysis.plots[0].title,
                bands=bands,
                labels=labels,
            )
        }
        summary_metrics = {
            "point_count": len(bands),
            "label_count": len(labels),
            "band_gap_ev": gap_info.get("band_gap_ev"),
        }
        return {"table_paths": table_paths, "plot_paths": plot_paths, "summary_metrics": summary_metrics}

    def _analyze_pdos(
        self,
        task_id: str,
        post_analysis: Any,
        work_path: Path,
        payload: dict[str, Any],
        parsed_path: Path,
        figures_path: Path,
    ) -> dict[str, Any]:
        dos_paths = sorted(work_path.glob(render_pack_string(f"{payload['PROJECT']}-DOS*", payload)))
        pdos_paths = sorted(work_path.glob(render_pack_string(f"{payload['PROJECT']}-PDOS*", payload)))
        dos = parse_cp2k_dos_text(dos_paths)
        pdos = parse_cp2k_pdos_text(pdos_paths)
        dos_rows = list(dos.get("rows") or [])
        pdos_rows = list(pdos.get("rows") or [])
        fermi = dos.get("fermi_if_present")
        if fermi is None:
            fermi = pdos.get("fermi_if_present")
        aligned_dos = [
            {"energy_minus_fermi": row["energy"] - (fermi or 0.0), "dos": row["dos"]}
            for row in dos_rows
        ]
        aligned_pdos = [
            {
                "series_label": row["series_label"],
                "energy_minus_fermi": row["energy"] - (fermi or 0.0),
                "pdos": row["pdos"],
            }
            for row in pdos_rows
        ]
        table_paths = {
            "total_dos": _write_csv(parsed_path / "total_dos.csv", ["energy_minus_fermi", "dos"], aligned_dos),
            "pdos_by_kind_and_l": _write_csv(
                parsed_path / "pdos_by_kind_and_l.csv",
                ["series_label", "energy_minus_fermi", "pdos"],
                aligned_pdos,
            ),
            "fermi_aligned_energy_grid": _write_json(
                parsed_path / "fermi_aligned_energy_grid.json",
                {"fermi_ev": fermi, "point_count": len(aligned_dos)},
            ),
            "band_gap_estimate_or_metal_flag": _write_json(
                parsed_path / "band_gap_estimate_or_metal_flag.json",
                _dos_gap_info(aligned_dos),
            ),
        }
        plot_paths = {
            "total_dos": self._plot_series(
                figures_path / render_pack_string(post_analysis.plots[0].output_png, payload),
                title=post_analysis.plots[0].title,
                x=[row["energy_minus_fermi"] for row in aligned_dos],
                series=[("dos", [row["dos"] for row in aligned_dos])],
                xlabel="energy_minus_fermi",
                ylabel="dos",
            ),
            "pdos_overlay": self._plot_grouped_series(
                figures_path / render_pack_string(post_analysis.plots[1].output_png, payload),
                title=post_analysis.plots[1].title,
                rows=aligned_pdos,
                x_key="energy_minus_fermi",
                y_key="pdos",
                label_key="series_label",
                xlabel="energy_minus_fermi",
                ylabel="pdos",
            ),
        }
        summary_metrics = {
            "dos_points": len(aligned_dos),
            "pdos_series_count": len(set(row["series_label"] for row in aligned_pdos)),
            "fermi_ev": fermi,
        }
        return {"table_paths": table_paths, "plot_paths": plot_paths, "summary_metrics": summary_metrics}

    def _analyze_vibrational(
        self,
        task_id: str,
        post_analysis: Any,
        work_path: Path,
        payload: dict[str, Any],
        parsed_path: Path,
        figures_path: Path,
    ) -> dict[str, Any]:
        eig_path = work_path / render_pack_string(f"{payload['PROJECT']}.eig", payload)
        molden_path = work_path / render_pack_string(f"{payload['PROJECT']}.molden", payload)
        eig = parse_cp2k_cartesian_eigs([eig_path])
        rows = list(eig.get("rows") or [])
        imaginary_count = sum(1 for row in rows if (row.get("frequency_cm-1") or 0.0) < 0.0)
        table_paths = {
            "frequency_list_cm-1": _write_csv(
                parsed_path / "frequency_list_cm-1.csv",
                ["mode_index", "frequency_cm-1"],
                rows,
            ),
            "imaginary_mode_count": _write_json(
                parsed_path / "imaginary_mode_count.json",
                {"imaginary_mode_count": imaginary_count},
            ),
            "mode_vectors": _write_json(
                parsed_path / "mode_vectors.json",
                {"molden_path": str(molden_path), "mode_count": len(rows)},
            ),
        }
        plot_paths = {
            "frequency_sticks": self._plot_stem(
                figures_path / render_pack_string(post_analysis.plots[0].output_png, payload),
                title=post_analysis.plots[0].title,
                x=[row["mode_index"] for row in rows],
                y=[row["frequency_cm-1"] for row in rows],
                xlabel="mode_index",
                ylabel="frequency_cm-1",
            )
        }
        summary_metrics = {
            "mode_count": len(rows),
            "imaginary_mode_count": imaginary_count,
        }
        return {"table_paths": table_paths, "plot_paths": plot_paths, "summary_metrics": summary_metrics}

    def _plot_series(
        self,
        output_path: Path,
        *,
        title: str,
        x: list[Any],
        series: list[tuple[str, list[Any]]],
        xlabel: str,
        ylabel: str,
    ) -> Path:
        plt = _matplotlib_pyplot()
        fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
        for label, values in series:
            ax.plot(x, values, label=label)
        ax.set_title(title)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        if len(series) > 1:
            ax.legend()
        ax.grid(True, alpha=0.25)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            fig.tight_layout()
            fig.savefig(output_path)
        plt.close(fig)
        return output_path

    def _plot_band_structure(
        self,
        output_path: Path,
        *,
        title: str,
        bands: list[dict[str, Any]],
        labels: list[dict[str, Any]],
    ) -> Path:
        plt = _matplotlib_pyplot()
        fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
        grouped: dict[int, list[tuple[float, float]]] = {}
        for row in bands:
            grouped.setdefault(int(row["band_index"]), []).append((float(row["kpath_distance"]), float(row["energy"])))
        for band_index in sorted(grouped):
            points = sorted(grouped[band_index], key=lambda item: item[0])
            ax.plot([item[0] for item in points], [item[1] for item in points], color="#0f172a", linewidth=1.0)
        for item in labels:
            ax.axvline(float(item["kpath_distance"]), color="#94a3b8", linewidth=0.8, alpha=0.7)
        ax.axhline(0.0, color="#dc2626", linewidth=0.8, linestyle="--", alpha=0.8)
        ax.set_title(title)
        ax.set_xlabel("kpath_distance")
        ax.set_ylabel("energy")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            fig.tight_layout()
            fig.savefig(output_path)
        plt.close(fig)
        return output_path

    def _plot_grouped_series(
        self,
        output_path: Path,
        *,
        title: str,
        rows: list[dict[str, Any]],
        x_key: str,
        y_key: str,
        label_key: str,
        xlabel: str,
        ylabel: str,
    ) -> Path:
        plt = _matplotlib_pyplot()
        fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(str(row[label_key]), []).append(row)
        for label, items in sorted(grouped.items()):
            points = sorted(items, key=lambda item: item[x_key])
            ax.plot([item[x_key] for item in points], [item[y_key] for item in points], label=label)
        ax.set_title(title)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        if grouped:
            ax.legend()
        ax.grid(True, alpha=0.25)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            fig.tight_layout()
            fig.savefig(output_path)
        plt.close(fig)
        return output_path

    def _plot_stem(
        self,
        output_path: Path,
        *,
        title: str,
        x: list[Any],
        y: list[Any],
        xlabel: str,
        ylabel: str,
    ) -> Path:
        plt = _matplotlib_pyplot()
        fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
        markerline, stemlines, baseline = ax.stem(x, y)
        plt.setp(markerline, color="#0f766e")
        plt.setp(stemlines, color="#0f766e")
        plt.setp(baseline, color="#94a3b8")
        ax.set_title(title)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.25)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            fig.tight_layout()
            fig.savefig(output_path)
        plt.close(fig)
        return output_path


def _write_csv(path: Path, fieldnames: list[str], rows: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    materialized = list(rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in materialized:
            writer.writerow({key: row.get(key) for key in fieldnames})
    return path


def _write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps_json(payload, pretty=True, sort_keys=True), encoding="utf-8")
    return path


def _parse_cell_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw_line.split()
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
    return rows


def _parse_geo_opt_energies(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    energies: list[float] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if "ENERGY| Total FORCE_EVAL" in line:
            parts = line.split()
            value = _safe_float(parts[-1])
            if value is not None:
                energies.append(value)
    for index, energy in enumerate(energies, start=1):
        rows.append({"geo_step": index, "total_energy_ha": energy})
    return rows


def _parse_bandstructure_rows(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    bands: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []
    if not path.exists():
        return bands, labels
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            parts = line[1:].strip().split()
            if len(parts) >= 3 and parts[0].upper() == "LABEL":
                labels.append({"label": parts[1], "kpath_distance": _safe_float(parts[2])})
            continue
        parts = line.split()
        if len(parts) >= 3:
            kdist = _safe_float(parts[0])
            band_index = _safe_int(parts[1])
            energy = _safe_float(parts[2])
            if kdist is None or energy is None or band_index <= 0:
                continue
            bands.append({"kpath_distance": kdist, "band_index": band_index, "energy": energy})
    return bands, [item for item in labels if item.get("kpath_distance") is not None]


def _band_gap_info(bands: list[dict[str, Any]]) -> dict[str, Any]:
    energies = [float(item["energy"]) for item in bands]
    occupied = [item for item in energies if item <= 0.0]
    unoccupied = [item for item in energies if item >= 0.0]
    vbm = max(occupied) if occupied else None
    cbm = min(unoccupied) if unoccupied else None
    gap = None
    if vbm is not None and cbm is not None:
        gap = max(0.0, cbm - vbm)
    return {"vbm_ev": vbm, "cbm_ev": cbm, "band_gap_ev": gap}


def _dos_gap_info(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"band_gap_estimate_ev": None, "is_metal": None}
    near_fermi = [row for row in rows if abs(float(row["energy_minus_fermi"])) <= 0.5]
    is_metal = any(float(row["dos"]) > 1e-6 for row in near_fermi)
    return {"band_gap_estimate_ev": 0.0 if is_metal else None, "is_metal": is_metal}


def _first_existing(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def _safe_float(value: Any) -> float | None:
    try:
        return float(str(value).replace("D", "E").replace("d", "e"))
    except Exception:
        return None


def _safe_int(value: Any) -> int:
    try:
        return int(float(str(value)))
    except Exception:
        return 0


def _matplotlib_pyplot():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ModuleNotFoundError as exc:  # pragma: no cover - depends on local env
        raise RuntimeError(
            "matplotlib is required for CP2K analysis plots. Run pip install -e . or install matplotlib>=3.8."
        ) from exc
    return plt
