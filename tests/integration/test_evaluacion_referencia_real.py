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
from main import app
from tests.integration.test_composicion_piloto import fixture, snapshot
from tests.integration.test_evaluacion_composicion import (
    _app_prueba,
    _comprobar_csv,
    _conteos,
    _evaluar,
    _metricas,
    _payload,
    _png,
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


def _comprobar_rechazos_ev_c02(client, content, result, mode, exact):
    valid = _payload(result, mode, exact)

    unconfirmed = deepcopy(valid)
    unconfirmed["association"]["confirmed"] = False

    unauthorized = deepcopy(valid)
    unauthorized["association"]["authorized_use"] = False

    invalid = b"referencia incompatible EV-C02"

    cases = (
        (content, exact, unconfirmed, "INVALID_REFERENCE"),
        (content, exact, unauthorized, "INVALID_REFERENCE"),
        (content, exact + b"!", valid, "INVALID_REFERENCE"),
        (content + b"!", exact, valid, "INPUT_MISMATCH"),
        (content, invalid, _payload(result, mode, invalid), "INVALID_REFERENCE"),
    )

    for original, reference, payload, code in cases:
        response = _evaluar(client, original, reference, payload)
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] == code


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_evaluacion_publicada_ev_c02(mode, monkeypatch):
    """Comprueba el endpoint publicado con proveedores reales."""
    case = fixture(mode)
    content, roi, _seeds, _beta, oracle = case

    exact = _crear_referencia_real(mode, content, roi, oracle)

    partial_oracle = oracle.copy()

    if mode == "2d":
        partial_oracle[0, 0] = 1
        partial_oracle[0, 1] = 0
    else:
        partial_oracle[1, 1, 1] = 1

    partial = _crear_referencia_real(mode, content, roi, partial_oracle)

    referencia_spy = Mock(wraps=traduccion.preparar_referencia)
    solver_spy = Mock(wraps=metodos.resolver_sor)
    metricas_spy = Mock(wraps=servicios.calcular_metricas)

    monkeypatch.setattr(traduccion, "preparar_referencia", referencia_spy)
    monkeypatch.setattr(metodos, "resolver_sor", solver_spy)
    monkeypatch.setattr(servicios, "calcular_metricas", metricas_spy)

    with TestClient(app) as client:
        result = _segmentar(client, mode, case)
        saved = deepcopy(snapshot(result))
        png = _png(client, content, result, mode)

        assert solver_spy.call_count == 1
        assert referencia_spy.call_count == metricas_spy.call_count == 0

        valid = _payload(result, mode, exact)

        a = _metricas(client, content, exact, valid)
        b = _metricas(client, content, partial, _payload(result, mode, partial))

        expected_a = (2, 2, 2, 0, 0) if mode == "2d" else (1, 1, 1, 0, 0)
        expected_b = (2, 2, 1, 1, 1) if mode == "2d" else (1, 2, 1, 0, 1)

        assert _conteos(a) == expected_a
        assert _conteos(b) == expected_b

        assert a["dice"] == a["iou"] == 1.0
        assert b["dice"] == pytest.approx(0.5 if mode == "2d" else 2 / 3)
        assert b["iou"] == pytest.approx(1 / 3 if mode == "2d" else 0.5)

        assert a["reference_id"] != b["reference_id"]
        assert a["run_id"] == b["run_id"] == result["run_id"]

        assert referencia_spy.call_count == metricas_spy.call_count == 2

        _comprobar_rechazos_ev_c02(client, content, result, mode, exact)

        assert referencia_spy.call_count == 3
        assert metricas_spy.call_count == 2

        # Recuperacion tras los rechazos sin repetir SOR.
        assert _metricas(client, content, exact, valid) == a

        _comprobar_csv(client, result, a)
        _comprobar_csv(client, result, b)

        assert _png(client, content, result, mode) == png
        assert snapshot(result) == saved

        assert solver_spy.call_count == 1
        assert referencia_spy.call_count == 4
        assert metricas_spy.call_count == 3
