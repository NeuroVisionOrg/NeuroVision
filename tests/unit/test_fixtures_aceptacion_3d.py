"""Valida la escritura y relectura real del material NIfTI sintetico con NiBabel."""

import gzip
import json
from collections.abc import Callable
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import nibabel as nib
import numpy as np
import pytest

from tests.apoyo.fixtures_aceptacion_3d import (
    codificar_nifti,
    crear_paquete_3d,
    escribir_paquete_3d,
)
from tests.apoyo.oraculos_aceptacion_3d import CasoNifti3D, crear_fx02, crear_fx04


@pytest.mark.parametrize("factory", [crear_fx02, crear_fx04])
@pytest.mark.parametrize("extension", [".nii", ".nii.gz"])
def test_nifti_serializa_escala_y_geometria(
    tmp_path: Path, factory: Callable[[], CasoNifti3D], extension: str
) -> None:
    case = factory()
    raw = codificar_nifti(case)
    path = tmp_path / f"{case.fixture_id}{extension}"
    path.write_bytes(gzip.compress(raw, mtime=0) if extension == ".nii.gz" else raw)
    image = nib.load(str(path))
    spatial = case.geometry.spatial
    assert spatial is not None
    assert isinstance(image, nib.Nifti1Image)
    assert image.shape == case.geometry.original_shape
    assert image.header.get_data_dtype() == np.dtype("int16")
    assert image.header.get_xyzt_units()[0] == "mm"
    assert image.header.get_zooms() == spatial.spacing_mm
    assert int(image.header["sform_code"]) == 1
    assert int(image.header["qform_code"]) == 0
    assert image.affine is not None
    np.testing.assert_array_equal(image.affine, spatial.h_original)
    assert isinstance(image.dataobj, nib.arrayproxy.ArrayProxy)
    assert image.dataobj.slope == case.slope
    assert image.dataobj.inter == case.intercept
    np.testing.assert_array_equal(image.dataobj.get_unscaled(), case.stored)
    expected_original = case.stored.astype(np.float64) * case.slope + case.intercept
    np.testing.assert_array_equal(image.get_fdata(), expected_original)
    canonical = nib.as_closest_canonical(image)
    assert canonical.shape == case.geometry.work_shape
    assert canonical.affine is not None
    assert nib.aff2axcodes(canonical.affine) == ("R", "A", "S")
    np.testing.assert_array_equal(canonical.affine, spatial.h_work)
    np.testing.assert_array_equal(canonical.get_fdata(), case.expected_work)


def test_paquete_3d_reproducible_en_mismo_entorno() -> None:
    assert crear_paquete_3d() == crear_paquete_3d()


def test_paquete_3d_integridad_identidades_y_manifiesto() -> None:
    with ZipFile(BytesIO(crear_paquete_3d())) as archive:
        assert archive.namelist() == [
            "FX-02.nii",
            "FX-02.nii.gz",
            "FX-04.nii",
            "FX-04.nii.gz",
            "manifest.json",
        ]
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["fixture_version"] == 1
        assert manifest["synthetic"] is True
        for entry, case in zip(manifest["cases"], (crear_fx02(), crear_fx04()), strict=True):
            assert entry["fixture_id"] == case.fixture_id
            assert entry["mode"] == "3d"
            assert entry["work_shape"] == list(case.geometry.work_shape)
            assert entry["original_shape"] == list(case.geometry.original_shape)
            plain, compressed = entry["files"]
            raw = archive.read(plain["filename"])
            zipped = archive.read(compressed["filename"])
            assert raw == codificar_nifti(case)
            assert gzip.decompress(zipped) == raw
            assert plain["input_id"] == sha256(raw).hexdigest()
            assert compressed["input_id"] == sha256(zipped).hexdigest()
            assert plain["input_id"] != compressed["input_id"]
        fx02, fx04 = manifest["cases"]
        assert fx02["expected"]["solution"] == [1 / 6] * 4 + [5 / 6] * 4
        assert fx04["expected"]["foreground_local_flat_index"] == 82
        assert fx04["expected"]["foreground_physical_ras_mm"] == [35, 39, 79]
        assert "solution" not in fx04["expected"]
        assert "mask" not in fx04["expected"]


def test_escritura_3d_no_sobreescribe(tmp_path: Path) -> None:
    destination = tmp_path / "fixtures.zip"
    escribir_paquete_3d(destination)
    assert destination.read_bytes() == crear_paquete_3d()
    with pytest.raises(FileExistsError):
        escribir_paquete_3d(destination)
    assert destination.read_bytes() == crear_paquete_3d()
