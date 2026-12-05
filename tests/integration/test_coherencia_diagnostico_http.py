"""AUD02: rechazo de diagnosticos incoherentes antes de las operaciones."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from capa_2_control.api.app import create_app
from capa_2_control.api.dto_snapshot import parsear_run_snapshot
from capa_2_control.recursos import ResourceLimits
from tests.integration import test_evaluacion_http as evaluacion
from tests.integration import test_exportacion_http as exportacion
from tests.integration.test_segmentacion_http import _error
from tests.unit.test_dto_snapshot import _payload


@pytest.fixture
def limits() -> ResourceLimits:
    return ResourceLimits(
        max_request_bytes=32_768,
        max_file_bytes=1024,
        max_json_bytes=16_384,
        max_decompressed_bytes=4096,
        max_axis_length=16,
        max_domain_elements=1024,
        max_roi_elements=64,
        max_unknowns=62,
        max_seeds=8,
        max_iterations=10,
        max_array_bytes=128,
        max_response_bytes=16_384,
        max_concurrent_requests=1,
    )


def _alterar(snapshot: dict[str, Any], defecto: str) -> None:
    if defecto == "tau":
        # El diagnostico y la configuracion coinciden entre si, pero tau < atol.
        snapshot["solver"]["atol"] = 1e-3
        snapshot["effective_solver"]["atol"] = 1e-3
    else:
        snapshot["solver"].update(iterations=2, sweeps=2, residual_history=[1.0, 1e-7, 0.0])


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("defecto", ["tau", "historial"])
def test_snapshot_rechaza_parada_incoherente(
    mode: str, defecto: str, limits: ResourceLimits
) -> None:
    snapshot = _payload(mode)
    _alterar(snapshot, defecto)
    message = "umbral efectivo" if defecto == "tau" else "otro barrido"
    with pytest.raises(ValidationError, match=message):
        parsear_run_snapshot(json.dumps(snapshot).encode(), limits=limits, geometry_atol_mm=0.0)


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("defecto", ["tau", "historial"])
@pytest.mark.parametrize("kind", ["numeric_csv", "processed_png"])
def test_exportacion_rechaza_antes_de_servicios(
    mode: str, defecto: str, kind: str, limits: ResourceLimits
) -> None:
    if kind == "numeric_csv":
        payload = exportacion.csv_request(mode)
        image = None
    else:
        payload = exportacion.png_request(mode, 1 if mode == "3d" else None)
        image = exportacion._CONTENT
    _alterar(payload["snapshot"], defecto)
    config, numeric, png = exportacion._config(limits, mode=mode)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = exportacion._post(client, payload, image=image)
    _error(response, 422, "INVALID_RESULT")
    assert numeric.calls == 0 and not png.calls


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("defecto", ["tau", "historial"])
def test_evaluacion_rechaza_antes_de_traduccion_y_servicios(
    mode: str, defecto: str, limits: ResourceLimits
) -> None:
    payload = evaluacion._request(mode)
    config, translation, service = evaluacion._config(payload, limits)
    _alterar(payload["snapshot"], defecto)
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = evaluacion._post(client, payload)
    _error(response, 422, "INVALID_RESULT")
    assert not translation.calls and service.calls == 0
