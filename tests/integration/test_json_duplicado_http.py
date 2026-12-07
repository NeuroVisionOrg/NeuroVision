"""Regresiones AUD02-B01: rechazo de nombres JSON duplicados."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from capa_2_control.api.app import create_app
from capa_2_control.recursos import ResourceLimits
from contratos.servicios import ExportResult
from tests.integration import test_evaluacion_http as ev
from tests.integration import test_exportacion_http as exp
from tests.integration import test_segmentacion_http as seg


@pytest.fixture
def limits() -> ResourceLimits:
    return ResourceLimits(
        max_request_bytes=32768,
        max_file_bytes=1024,
        max_json_bytes=16384,
        max_decompressed_bytes=4096,
        max_axis_length=16,
        max_domain_elements=1024,
        max_roi_elements=64,
        max_unknowns=62,
        max_seeds=8,
        max_iterations=10,
        max_array_bytes=128,
        max_response_bytes=16384,
        max_concurrent_requests=1,
    )


def _duplicar(
    payload: dict[str, Any],
    original: str,
    repetido: str,
) -> str:
    raw = json.dumps(payload)
    assert original in raw
    return raw.replace(original, f"{repetido}, {original}", 1)


@pytest.mark.parametrize(
    "raw",
    [
        '{"contract_version":"2","mode":"3d","mode":"2d"}',
        '{"contract_version":"2","mode":"2d","mode":"2d"}',
        r'{"contract_version":"2","\u006dode":"3d","mode":"2d"}',
    ],
)
def test_preview_json_duplicado(
    raw: str,
    limits: ResourceLimits,
) -> None:
    calls: list[str] = []

    with TestClient(create_app(limits, segmentation=seg._config(calls))) as client:

        def post(content: str):
            return client.post(
                "/api/v1/previsualizar",
                files={"image": ("fixture.bin", seg._CONTENT)},
                data={"request": content},
            )

        response = post(raw)
        seg._error(response, 400, "MALFORMED_REQUEST")
        assert not calls

        valid = post('{"contract_version":"2","mode":"2d"}')
        assert valid.status_code == 200, valid.text


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize(
    ("original", "repetido"),
    [
        ('"omega": 1.1', '"omega": 2.0'),
        ('"label": "background"', '"label": "foreground"'),
    ],
)
def test_segmentacion_json_duplicado(
    mode: str,
    original: str,
    repetido: str,
    limits: ResourceLimits,
) -> None:
    calls: list[str] = []
    payload = seg._request(mode)

    raw = _duplicar(payload, original, repetido)

    with TestClient(create_app(limits, segmentation=seg._config(calls))) as client:
        response = seg._post(client, raw)
        seg._error(response, 400, "MALFORMED_REQUEST")
        assert not calls

        valid = seg._post(client, payload)
        assert valid.status_code == 200, valid.text


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("previous", ["false", "true"])
def test_evaluacion_json_duplicado(
    mode: str,
    previous: str,
    limits: ResourceLimits,
) -> None:
    payload = ev._request(mode)

    config, translation, services = ev._config(payload, limits)

    raw = _duplicar(
        payload,
        '"authorized_use": true',
        f'"authorized_use": {previous}',
    )

    with TestClient(create_app(limits, evaluation=config)) as client:
        response = ev._post(client, raw)
        seg._error(response, 400, "MALFORMED_REQUEST")
        assert not translation.calls
        assert services.calls == 0

        valid = ev._post(client, payload)
        assert valid.status_code == 200, valid.text


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("kind", ["numeric_csv", "processed_png"])
def test_exportacion_json_duplicado(
    mode: str,
    kind: str,
    limits: ResourceLimits,
) -> None:
    if kind == "numeric_csv":
        payload = exp.csv_request(mode)
        exp._omit_mask(payload)
        image = None
    else:
        payload = exp.png_request(
            mode,
            1 if mode == "3d" else None,
        )
        image = exp._CONTENT

    config, numeric, png = exp._config(limits, mode=mode)

    numeric.result = ExportResult(
        "fixture.csv",
        "text/csv",
        b"iteration,residual\r\n0,1\r\n",
    )

    raw = _duplicar(
        payload,
        '"contract_version": "2"',
        '"contract_version": "1"',
    )

    with TestClient(create_app(limits, exportation=config)) as client:
        response = exp._post(client, raw, image=image)
        seg._error(response, 400, "MALFORMED_REQUEST")
        assert numeric.calls == 0
        assert not png.calls

        valid = exp._post(client, payload, image=image)
        assert valid.status_code == 200, valid.text
