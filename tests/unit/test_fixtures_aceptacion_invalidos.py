"""Relee encabezados y verifica integridad de los archivos FX-07, no su admision."""

import gzip
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import nibabel as nib
import numpy as np
import pytest

from tests.apoyo.fixtures_aceptacion_invalidos import (
    archivos_fx07_3d,
    crear_paquete_invalidos,
    escribir_paquete_invalidos,
)
from tests.apoyo.oraculos_aceptacion_invalidos import archivos_fx07_2d


def _header(name: str) -> nib.Nifti1Header:
    case = next(c for c in archivos_fx07_3d() if c.filename == f"FX-07-{name}.nii")
    return nib.Nifti1Header(case.content[:348], check=False)


def test_fx07_cuatro_dimensiones() -> None:
    assert _header("4d").get_data_shape() == (4, 2, 2, 1)


def test_fx07_unidades_desconocidas() -> None:
    assert _header("units").get_xyzt_units()[0] == "unknown"


def test_fx07_anisotropia() -> None:
    header = _header("anisotropy")
    np.testing.assert_array_equal(header.get_sform(), np.diag([1, 1, 2, 1]))
    assert header.get_zooms() == (1.0, 1.0, 2.0)


def test_fx07_oblicuidad() -> None:
    block = _header("oblique").get_sform()[:3, :3]
    np.testing.assert_allclose(block.T @ block, np.eye(3), atol=1e-7)
    assert abs(block[0, 1]) > 0.5 and abs(block[0, 0]) > 0.5


def test_fx07_afin_singular() -> None:
    header = _header("singular")
    assert int(header["sform_code"]) == 1
    assert int(header["qform_code"]) == 0
    assert np.linalg.det(header.get_sform()[:3, :3]) == 0


def test_fx07_afines_ambiguas() -> None:
    header = _header("ambiguous")
    assert int(header["sform_code"]) == int(header["qform_code"]) == 1
    np.testing.assert_array_equal(header.get_sform(), np.eye(4))
    qform = header.get_qform()
    assert qform[0, 3] == 10
    assert not np.array_equal(qform, header.get_sform())


def test_fx07_intensidad_no_finita() -> None:
    case = next(c for c in archivos_fx07_3d() if c.filename == "FX-07-nonfinite.nii")
    image = nib.Nifti1Image.from_bytes(case.content)
    data = image.get_fdata()
    assert data.shape == (4, 2, 2)
    assert np.isnan(data[0, 0, 0])
    assert np.count_nonzero(~np.isfinite(data)) == 1


def test_fx07_gzip_truncado() -> None:
    case = next(c for c in archivos_fx07_3d() if c.filename == "FX-07-truncado.nii.gz")
    with pytest.raises(EOFError):
        gzip.decompress(case.content)


def test_fx07_paquete_reproducible_y_coherente() -> None:
    first = crear_paquete_invalidos()
    assert first == crear_paquete_invalidos()
    cases = (*archivos_fx07_2d(), *archivos_fx07_3d())
    with ZipFile(BytesIO(first)) as archive:
        assert archive.namelist() == [*(c.filename for c in cases), "manifest.json"]
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["fixture_id"] == "FX-07"
        assert manifest["synthetic"] is True
        for entry, case in zip(manifest["files"], cases, strict=True):
            content = archive.read(entry["filename"])
            assert content == case.content
            assert entry["input_id"] == sha256(content).hexdigest()
            assert entry["stage"] == case.stage
            assert entry["expected_code"] == case.code
            assert entry["expected_http_status"] == case.http_status
        assert len(manifest["selection_fragments"]) == 7
        assert set(manifest["isolated_mesh_masks"]) == {"empty", "full", "truncated", "thin"}
        assert manifest["graphs"]["underflow"]["beta"] == 1000


def test_fx07_paquete_no_sobreescribe(tmp_path: Path) -> None:
    path = tmp_path / "invalidos.zip"
    escribir_paquete_invalidos(path)
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        escribir_paquete_invalidos(path)
    assert path.read_bytes() == original
