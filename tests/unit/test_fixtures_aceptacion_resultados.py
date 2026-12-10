"""Relectura NIfTI, integridad del manifiesto y generacion bajo demanda."""

import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import nibabel as nib
import numpy as np
import pytest

from tests.apoyo.fixtures_aceptacion_resultados import (
    crear_paquete_resultados,
    escribir_paquete_resultados,
)
from tests.apoyo.oraculos_aceptacion_resultados import crear_fx05


@pytest.mark.parametrize("size", [8, 16])
def test_fx05_nifti_y_referencia_misma_cuadricula(tmp_path: Path, size: int) -> None:
    phantom = crear_fx05(size)
    fixture_id = phantom.entrada.fixture_id
    with ZipFile(BytesIO(crear_paquete_resultados())) as archive:
        for name, values in (
            (f"{fixture_id}.nii.gz", phantom.entrada.stored),
            (f"{fixture_id}-reference.nii.gz", phantom.reference_labels),
        ):
            path = tmp_path / name
            path.write_bytes(archive.read(name))
            image = nib.load(str(path))
            assert isinstance(image, nib.Nifti1Image)
            assert image.shape == (size,) * 3
            assert image.header.get_data_dtype() == np.dtype("int16")
            assert image.header.get_xyzt_units()[0] == "mm"
            assert image.header.get_zooms() == (1.0, 1.0, 1.0)
            assert int(image.header["sform_code"]) == 1
            assert int(image.header["qform_code"]) == 0
            np.testing.assert_array_equal(image.affine, np.eye(4))
            assert nib.aff2axcodes(image.affine) == ("R", "A", "S")
            assert isinstance(image.dataobj, nib.arrayproxy.ArrayProxy)
            assert image.dataobj.slope == 1.0
            assert image.dataobj.inter == 0.0
            np.testing.assert_array_equal(image.get_fdata(), values)


def test_manifiesto_y_identidades_de_fantomas() -> None:
    with ZipFile(BytesIO(crear_paquete_resultados())) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == [
            "FX-05-8.nii.gz",
            "FX-05-8-reference.nii.gz",
            "FX-05-16.nii.gz",
            "FX-05-16-reference.nii.gz",
            "manifest.json",
        ]
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["fixture_version"] == 1
        assert manifest["synthetic"] is True
        for entry, unknowns, reference_count in zip(
            manifest["phantoms"], (215, 2743), (64, 512), strict=True
        ):
            assert entry["input_id"] == sha256(archive.read(entry["filename"])).hexdigest()
            reference = archive.read(entry["reference_filename"])
            assert entry["reference_id"] == sha256(reference).hexdigest()
            assert entry["input_id"] != entry["reference_id"]
            assert entry["reference_policy"] == "ITKSNAP_LABEL_2"
            assert entry["reference_role"] == "evaluation_only_synthetic"
            assert entry["expected"]["unknown_count"] == unknowns
            assert entry["expected"]["reference_foreground_count"] == reference_count
            assert "mask" not in entry["expected"]
            assert "solution" not in entry["expected"]
            assert "dice" not in entry["expected"]
        mesh = manifest["mesh_oracle"]
        assert mesh["role"] == "isolated_mesh_fixture"
        assert mesh["expected"]["physical_min"] == [28.0, 38.0, 72.0]
        assert mesh["expected"]["physical_max"] == [34.0, 44.0, 78.0]
        assert np.count_nonzero(mesh["mask"]) == 27
        metrics = manifest["metrics_oracles"]
        assert len(metrics) == 6
        assert metrics[0]["expected"]["dice"] == 2 / 3
        assert metrics[0]["expected"]["iou"] == 1 / 2
        assert metrics[-1]["expected"]["dice"] is None
        assert metrics[-1]["expected"]["iou"] is None


def test_paquete_resultados_reproducible() -> None:
    assert crear_paquete_resultados() == crear_paquete_resultados()


def test_paquete_resultados_no_sobreescribe(tmp_path: Path) -> None:
    destination = tmp_path / "resultados.zip"
    escribir_paquete_resultados(destination)
    original = destination.read_bytes()
    with pytest.raises(FileExistsError):
        escribir_paquete_resultados(destination)
    assert destination.read_bytes() == original
