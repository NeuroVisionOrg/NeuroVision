"""Integracion HTTP con el proveedor real de referencias 2D y 3D."""

from copy import deepcopy
from gzip import decompress
from io import BytesIO
from unittest.mock import Mock

import nibabel as nib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from capa_3_traduccion import api_publica as traduccion
from capa_4_metodos import api_publica as metodos
from capa_5_servicios import api_publica as servicios
from tests.integration.test_composicion_piloto import fixture, snapshot
from tests.integration.test_evaluacion_composicion import (
    _app_prueba,
    _conteos,
    _evaluar,
    _metricas,
    _payload,
    _segmentar,
)


def _crear_referencia_real(mode, content, roi, oracle):
    """Construye archivos de referencia a partir del oraculo independiente."""
    if mode == "2d":
        with Image.open(BytesIO(content)) as original:
            ancho, alto = original.size

        referencia = np.zeros((alto, ancho), dtype=np.uint8)

        referencia[
            roi["y_min"] : roi["y_max"],
            roi["x_min"] : roi["x_max"],
        ] = oracle.astype(np.uint8) * 255

        with BytesIO() as salida:
            Image.fromarray(referencia).save(salida, format="PNG")
            return salida.getvalue()

    # Descomprimir el fixture si utiliza el formato NIfTI gzip.
    contenido_nifti = decompress(content) if content.startswith(b"\x1f\x8b") else content

    original = nib.Nifti1Image.from_bytes(contenido_nifti)
    original_ras = nib.as_closest_canonical(original)

    referencia = np.zeros(
        original_ras.shape,
        dtype=np.int16,
    )

    referencia[
        roi["i_min"] : roi["i_max"],
        roi["j_min"] : roi["j_max"],
        roi["k_min"] : roi["k_max"],
    ] = oracle.astype(np.int16) * 2

    imagen = nib.Nifti1Image(
        referencia,
        original_ras.affine,
    )

    imagen.header.set_xyzt_units("mm")
    imagen.set_sform(original_ras.affine, code=1)
    imagen.set_qform(original_ras.affine, code=0)
    imagen.header.set_slope_inter(1.0, 0.0)

    return imagen.to_bytes()


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_evaluacion_con_referencia_real(mode, monkeypatch):
    """Evalua referencias reales sin modificar ni repetir la segmentacion."""
    case = fixture(mode)
    content, roi, _seeds, _beta, oracle = case

    # Observar las operaciones reales sin sustituir su implementacion.
    referencia_spy = Mock(wraps=traduccion.preparar_referencia)
    solver_spy = Mock(wraps=metodos.resolver_sor)
    metricas_spy = Mock(wraps=servicios.calcular_metricas)

    monkeypatch.setattr(traduccion, "preparar_referencia", referencia_spy)
    monkeypatch.setattr(metodos, "resolver_sor", solver_spy)
    monkeypatch.setattr(servicios, "calcular_metricas", metricas_spy)

    # Referencia independiente de la mascara calculada por SOR.
    referencia = _crear_referencia_real(mode, content, roi, oracle)

    with TestClient(_app_prueba()) as client:
        resultado = _segmentar(client, mode, case)
        guardado = deepcopy(snapshot(resultado))

        # La segmentacion no debe consultar ninguna referencia.
        assert solver_spy.call_count == 1
        assert referencia_spy.call_count == 0
        assert metricas_spy.call_count == 0

        metricas = _metricas(
            client,
            content,
            referencia,
            _payload(resultado, mode, referencia),
        )

        # El oraculo independiente coincide con la solucion esperada.
        esperado = (2, 2, 2, 0, 0) if mode == "2d" else (1, 1, 1, 0, 0)

        assert _conteos(metricas) == esperado
        assert metricas["dice"] == 1.0
        assert metricas["iou"] == 1.0

        assert referencia_spy.call_count == 1
        assert metricas_spy.call_count == 1

        # Una referencia invalida debe afectar solo la evaluacion.
        invalida = b"referencia incompatible"

        respuesta = _evaluar(
            client,
            content,
            invalida,
            _payload(resultado, mode, invalida),
        )

        assert respuesta.status_code == 422
        assert respuesta.json()["error"]["code"] == "INVALID_REFERENCE"

        # El solver no debe ejecutarse nuevamente.
        assert solver_spy.call_count == 1
        assert metricas_spy.call_count == 1

        # La ejecucion original permanece intacta.
        assert snapshot(resultado) == guardado
