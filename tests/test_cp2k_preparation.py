from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ase import Atoms
from ase.io import write as ase_write

from autosimlab.cp2k import Cp2kTaskPreparationService, Cp2kTaskRepository


PACK_ROOT = ROOT.parent / "autosimlab_cp2k_codex_pack"


def _write_periodic_cif(path: Path) -> Path:
    atoms = Atoms(
        "SiC",
        positions=[(0.0, 0.0, 0.0), (1.09, 1.09, 1.09)],
        cell=[4.36, 4.36, 4.36],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_repeated_species_cif(path: Path) -> Path:
    atoms = Atoms(
        "Si2C2",
        positions=[
            (0.0, 0.0, 0.0),
            (1.09, 1.09, 1.09),
            (2.18, 2.18, 0.0),
            (3.27, 3.27, 1.09),
        ],
        cell=[5.45, 5.45, 5.45],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_ceo2_cif(path: Path) -> Path:
    atoms = Atoms(
        "CeO2",
        positions=[(0.0, 0.0, 0.0), (1.3, 1.3, 0.0), (1.3, 0.0, 1.3)],
        cell=[5.4, 5.4, 5.4],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def _write_uo2_cif(path: Path) -> Path:
    atoms = Atoms(
        "UO2",
        positions=[(0.0, 0.0, 0.0), (1.35, 1.35, 0.0), (1.35, 0.0, 1.35)],
        cell=[5.47, 5.47, 5.47],
        pbc=True,
    )
    ase_write(path, atoms, format="cif")
    return path


def test_preview_from_cif_builds_geo_opt_input_and_script(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "sic.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.script_name == "job.pbs"
    assert "PROJECT sic" in preview.rendered_input
    assert "DZVP-MOLOPT-SR-GTH-q4" in preview.rendered_input
    assert "GTH-PBE-q4" in preview.rendered_input
    assert "mpirun -np $MPI_RANKS" in preview.script_content
    assert "structure:" in preview.context_text
    assert "parameters:" in preview.context_text
    assert preview.structure_summary["formula"]


def test_preview_from_cif_builds_band_path_block(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_periodic_cif(tmp_path / "band.cif")

    preview = service.preview_from_cif(
        "band_structure_kpath",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "&KPOINT_SET" in preview.rendered_input
    assert "SPECIAL_POINT" in preview.rendered_input
    assert preview.structure_summary["band_segments"] >= 1
    assert preview.structure_summary["suggested_k_mesh"]


def test_preview_from_cif_handles_repeated_species(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_repeated_species_cif(tmp_path / "sic_repeat.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert preview.structure_summary["natoms"] == 4
    coord_lines = [line.strip() for line in preview.rendered_input.splitlines() if line.strip().startswith(("Si ", "C "))]
    assert sum(1 for line in coord_lines if line.startswith("Si ")) >= 2
    assert sum(1 for line in coord_lines if line.startswith("C ")) >= 2


def test_preview_from_cif_adds_ucl_basis_file_for_lanthanides(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_ceo2_cif(tmp_path / "ceo2.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "BASIS_SET_FILE_NAME BASIS_MOLOPT_UCL" in preview.rendered_input
    assert "BASIS_SET_FILE_NAME BASIS_MOLOPT" in preview.rendered_input
    assert "POTENTIAL_FILE_NAME GTH_POTENTIALS" in preview.rendered_input


def test_preview_from_cif_adds_actinide_basis_and_potential_files(tmp_path: Path) -> None:
    repo = Cp2kTaskRepository(PACK_ROOT)
    service = Cp2kTaskPreparationService(repo)
    cif_path = _write_uo2_cif(tmp_path / "uo2.cif")

    preview = service.preview_from_cif(
        "geo_opt_periodic_gamma_ot",
        cif_path=cif_path,
        target_name="zstu_grjin",
        queue="sugon",
        ppn=64,
        walltime="24:00:00",
    )

    assert "BASIS_SET_FILE_NAME BASIS_MOLOPT_AcPP1" in preview.rendered_input
    assert "POTENTIAL_FILE_NAME AcPP1_POTENTIALS" in preview.rendered_input
