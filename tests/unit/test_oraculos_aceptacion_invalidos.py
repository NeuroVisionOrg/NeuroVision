"""Valida FX-07 y guardas existentes; no ejecuta Traduccion, SOR ni Servicios."""

import json
from hashlib import sha256
from io import BytesIO
from math import exp
from uuid import UUID

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError
from scipy.sparse import csr_array
from skimage.measure import marching_cubes

from capa_2_control.api.dto_arreglos import ArrayDTO
from capa_2_control.api.dto_entrada import parsear_segment_request
from contratos.sistema import LinearSystem
from tests.apoyo.oraculos_aceptacion_invalidos import (
    SeleccionFX07,
    archivos_fx07_2d,
    arreglo_fx07,
    grafo_fx07,
    mascaras_fx07,
    selecciones_fx07,
)


@pytest.mark.parametrize("name, mode", [("rgb", "RGB"), ("rgba", "RGBA")])
def test_fx07_color_y_alfa(name: str, mode: str) -> None:
    case = next(c for c in archivos_fx07_2d() if c.filename == f"FX-07-{name}.png")
    with Image.open(BytesIO(case.content)) as image:
        assert image.format == "PNG"
        assert image.mode == mode
        pixel = np.asarray(image)[0, 0]
        if mode == "RGB":
            assert len(set(pixel)) == 3
        else:
            assert pixel[3] == 100
    assert case.code == "UNSUPPORTED_COLOR"


def test_fx07_formato_real_no_coincide_con_extension() -> None:
    case = next(c for c in archivos_fx07_2d() if c.filename == "FX-07-falso.png")
    with Image.open(BytesIO(case.content)) as image:
        assert image.format == "GIF"
        image.load()
    assert case.code == "UNSUPPORTED_FORMAT"
    assert case.http_status == 415


def test_fx07_png_truncado() -> None:
    case = next(c for c in archivos_fx07_2d() if c.filename == "FX-07-truncado.png")
    with pytest.raises(OSError), Image.open(BytesIO(case.content)) as image:
        image.load()
    assert case.code == "INVALID_IMAGE"


def test_fx07_orientacion_exif_no_identidad() -> None:
    case = next(c for c in archivos_fx07_2d() if c.filename == "FX-07-exif.jpg")
    with Image.open(BytesIO(case.content)) as image:
        assert image.mode == "L"
        assert image.size == (3, 2)
        assert image.getexif()[274] == 6
    assert case.code == "UNSUPPORTED_GEOMETRY"


@pytest.mark.parametrize("case", selecciones_fx07(), ids=lambda case: case.name)
def test_fx07_seleccion_rechazada_por_contrato_real(case: SeleccionFX07) -> None:
    request = {
        "contract_version": "2",
        "request_id": str(UUID(int=1)),
        "input_id": sha256(b"fixture de seleccion, sin archivo").hexdigest(),
        "preparation_version": "fixture-v1",
        "model": {"beta": 0, "threshold": 0.5},
        "solver": {"omega": 1.2, "rtol": 1e-6, "atol": 1e-10, "max_iterations": 2000},
        **case.fragment,
    }
    with pytest.raises(ValidationError) as error:
        parsear_segment_request(json.dumps(request))
    assert any(item["type"] == case.code for item in error.value.errors())


def test_fx07_subdesbordamiento_no_es_una_imagen_invalida() -> None:
    case = next(c for c in archivos_fx07_2d() if c.filename == "FX-07-subdesbordamiento.png")
    with Image.open(BytesIO(case.content)) as image:
        np.testing.assert_array_equal(np.asarray(image), [[0, 0, 255, 255]])
    # Si se ignora el peso nulo, el componente derecho queda sin semillas.
    assert exp(-1000.0 * (0.0 - 1.0) ** 2) == 0.0
    assert case.stage == "system"
    assert case.code == "INVALID_WEIGHTS"


def test_fx07_grafo_desconectado_con_diagonal_positiva() -> None:
    disconnected = grafo_fx07()["disconnected"]
    assert isinstance(disconnected, dict)
    assert disconnected["edges"] == [[0, 1], [2, 3]]
    assert disconnected["seed_flat_indices"] == [0, 1]
    assert disconnected["unknown_flat_indices"] == [2, 3]
    system = LinearSystem(
        csr_array(np.array(disconnected["A_dense_oracle"], dtype=np.float64)),
        np.array(disconnected["b"], dtype=np.float64),
    )
    # LinearSystem valida estructura, no conectividad ni SPD.
    assert np.all(system.A.diagonal() > 0)
    np.testing.assert_array_equal(system.A @ np.ones(2), [0, 0])
    np.testing.assert_allclose(np.linalg.eigvalsh(system.A.toarray()), [0, 2], atol=1e-14)
    assert disconnected["expected_code"] == "UNSEEDED_COMPONENT"


@pytest.mark.parametrize("name", ["empty", "full", "thin"])
def test_fx07_sin_superficie_extraible(name: str) -> None:
    mask = mascaras_fx07()[name]
    assert mask.dtype == np.dtype("bool")
    with pytest.raises(ValueError):
        marching_cubes(mask.astype(np.float32), level=0.5)


def test_fx07_superficie_truncada_no_exige_cierre() -> None:
    mask = mascaras_fx07()["truncated"]
    assert np.any(mask[0, :, :])
    vertices, faces, _, _ = marching_cubes(mask.astype(np.float32), level=0.5)
    assert vertices[:, 0].min() == 0
    assert faces.size > 0
    # Aristas de una sola cara: la superficie abierta no se debe tapar.
    edges = np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    assert np.any(counts == 1)


def test_fx07_arreglo_truncado_rechazado_por_dto() -> None:
    with pytest.raises(ValidationError, match="longitud Base64"):
        ArrayDTO.model_validate_json(json.dumps(arreglo_fx07()))
