"""Valida los propios fixtures; no acredita las implementaciones productivas."""

import json
from collections.abc import Callable
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest
from PIL import Image

from contratos.imagen import SeedLabel
from tests.apoyo.fixtures_aceptacion_2d import (
    CasoPNG2D,
    crear_fx01,
    crear_fx03,
    crear_paquete_2d,
    escribir_paquete_2d,
    oraculo_fx01,
)


@pytest.mark.parametrize("factory", [crear_fx01, crear_fx03])
def test_png_es_escalar_y_preserva_pixeles(factory: Callable[[], CasoPNG2D]) -> None:
    caso = factory()
    with Image.open(BytesIO(caso.png())) as image:
        assert image.format == "PNG"
        assert image.mode == "L"
        assert image.size == (caso.pixels.shape[1], caso.pixels.shape[0])
        assert np.asarray(image).dtype == np.uint8
        np.testing.assert_array_equal(np.asarray(image), caso.pixels)


def test_fx01_imagen_uniforme_y_semillas() -> None:
    caso = crear_fx01()
    np.testing.assert_array_equal(caso.pixels, [[128, 128], [128, 128]])
    assert (caso.roi.x_min, caso.roi.y_min, caso.roi.x_max, caso.roi.y_max) == (0, 0, 2, 2)
    assert [(s.x, s.y, s.label) for s in caso.seeds.seeds] == [
        (0, 0, SeedLabel.BACKGROUND),
        (1, 0, SeedLabel.FOREGROUND),
    ]


def test_fx01_sistema_csr_y_solucion_analitica() -> None:
    oracle = oraculo_fx01()
    system = oracle.system
    assert system.n == 2
    assert system.A.has_canonical_format
    assert system.A.nnz == 4
    assert system.A.dtype == system.b.dtype == np.dtype("float64")
    dense = system.A.toarray()  # Solo la matriz de dos incognitas del oraculo.
    np.testing.assert_array_equal(dense, [[2.0, -1.0], [-1.0, 2.0]])
    np.testing.assert_array_equal(system.b, [0.0, 1.0])
    np.testing.assert_allclose(np.linalg.eigvalsh(dense), [1.0, 3.0], rtol=0, atol=1e-14)
    np.testing.assert_allclose(system.A @ oracle.solution, system.b, rtol=0, atol=1e-14)
    np.testing.assert_allclose(
        np.linalg.solve(dense, system.b), oracle.solution, rtol=0, atol=1e-14
    )


def test_fx01_probabilidades_mascara_y_contorno_esperados() -> None:
    oracle = oraculo_fx01()
    np.testing.assert_array_equal(oracle.probability_map[0, :], [0.0, 1.0])
    np.testing.assert_array_equal(oracle.probability_map[1, :], oracle.solution)
    np.testing.assert_array_equal(oracle.mask, [[False, True], [False, True]])
    np.testing.assert_array_equal(oracle.mask, oracle.probability_map >= oracle.model.threshold)
    np.testing.assert_array_equal(oracle.boundary_mask, oracle.mask)
    assert oracle.mask.dtype == oracle.boundary_mask.dtype == np.dtype("bool")


def test_fx01_configuracion_de_prueba() -> None:
    oracle = oraculo_fx01()
    config = oracle.solver
    assert oracle.model.beta == 0.0
    assert oracle.model.threshold == 0.5
    assert config.method.value == "sor"
    assert config.omega == 1.2
    assert config.rtol == 1e-6
    assert config.atol == 1e-10
    assert config.max_iterations == 2000
    assert config.x0 is None
    tau = max(config.atol, config.rtol * np.linalg.norm(oracle.system.b))
    assert tau == pytest.approx(1e-6, rel=0, abs=1e-15)


def test_fx03_patron_asimetrico_y_forma_rectangular() -> None:
    pixels = crear_fx03().pixels
    assert pixels.shape == (80, 120)
    assert pixels[25, 34] == 93
    assert pixels[34, 25] == 84
    assert pixels[0, 0] == 0
    assert pixels[79, 119] == 61
    assert pixels.min() == 0
    assert pixels.max() == 255


def test_fx03_roi_exclusiva_y_normalizacion_local() -> None:
    caso = crear_fx03()
    roi = caso.roi
    crop = caso.pixels[roi.y_min : roi.y_max, roi.x_min : roi.x_max]
    assert crop.shape == (40, 40)
    assert crop[0, 0] == crop.min() == 50
    assert crop[-1, -1] == crop.max() == 167
    assert caso.pixels[roi.y_max - 1, roi.x_max] == 169
    assert caso.pixels[roi.y_max, roi.x_max - 1] == 168
    # Oraculo de un punto, no normalizador de producto.
    normalized = (float(crop[15, 14]) - 50.0) / 117.0
    assert normalized == pytest.approx(43 / 117, rel=0, abs=1e-15)


def test_fx03_semillas_globales_locales_e_indice_plano() -> None:
    caso = crear_fx03()
    indices = []
    for seed in caso.seeds.seeds:
        x = seed.x - caso.roi.x_min
        y = seed.y - caso.roi.y_min
        assert 0 <= x < caso.roi.width
        assert 0 <= y < caso.roi.height
        indices.append(y * caso.roi.width + x)
    assert indices == [0, 614]
    assert caso.seeds.seeds[1].label == SeedLabel.FOREGROUND
    assert divmod(indices[1], 40) == (15, 14)


@pytest.mark.parametrize("factory", [crear_fx01, crear_fx03])
def test_crear_fixture_no_comparte_arreglos_mutables(factory: Callable[[], CasoPNG2D]) -> None:
    first = factory()
    second = factory()
    assert not np.shares_memory(first.pixels, second.pixels)
    first.pixels[0, 0] = 17
    assert second.pixels[0, 0] != 17


def test_oraculos_no_comparten_memoria() -> None:
    first = oraculo_fx01()
    second = oraculo_fx01()
    for a, b in (
        (first.system.A.data, second.system.A.data),
        (first.system.b, second.system.b),
        (first.solution, second.solution),
        (first.probability_map, second.probability_map),
        (first.mask, second.mask),
        (first.boundary_mask, second.boundary_mask),
    ):
        assert not np.shares_memory(a, b)


def test_paquete_reproducible_en_el_mismo_entorno() -> None:
    assert crear_paquete_2d() == crear_paquete_2d()


def test_paquete_manifest_y_png_coinciden() -> None:
    with ZipFile(BytesIO(crear_paquete_2d())) as archive:
        assert archive.namelist() == ["FX-01.png", "FX-03.png", "manifest.json"]
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["fixture_version"] == 1
        assert manifest["synthetic"] is True
        for entry, caso in zip(manifest["cases"], (crear_fx01(), crear_fx03()), strict=True):
            assert entry["fixture_id"] == caso.fixture_id
            assert entry["mode"] == "2d"
            assert entry["work_shape"] == list(caso.pixels.shape)
            content = archive.read(entry["filename"])
            assert entry["input_id"] == sha256(content).hexdigest()
            assert content == caso.png()
        fx01, fx03 = manifest["cases"]
        assert fx01["expected"]["solution"] == [1 / 3, 2 / 3]
        assert fx01["expected"]["mask"] == [[0, 1], [0, 1]]
        assert fx03["expected"]["foreground_local_flat_index"] == 614
        assert "solution" not in fx03["expected"]
        assert "mask" not in fx03["expected"]


def test_escritura_no_sobreescribe_archivos(tmp_path: Path) -> None:
    destination = tmp_path / "fixtures.zip"
    escribir_paquete_2d(destination)
    assert destination.read_bytes() == crear_paquete_2d()
    with pytest.raises(FileExistsError):
        escribir_paquete_2d(destination)
    assert destination.read_bytes() == crear_paquete_2d()
