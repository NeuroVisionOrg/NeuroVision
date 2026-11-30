"""Regresion AUD-01: integridad multipart y advertencias publicas de Control."""

import json
from collections.abc import Callable
from dataclasses import dataclass, replace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from capa_2_control.api.app import create_app
from capa_2_control.recursos import ResourceLimits
from contratos.datos import DecodedData, PreviewData
from tests.integration import test_evaluacion_http as evaluacion
from tests.integration import test_exportacion_http as exportacion
from tests.integration import test_segmentacion_http as segmentacion
from tests.unit import test_previsualizacion_control as preview

_BOUNDARY = b"nv-integrity-fixture"
_MEDIA_TYPE = "multipart/form-data; boundary=nv-integrity-fixture"
_PRIVATE = "AUDIT_ONLY_PRIVATE_PATH/fixture.png"

type MultipartPart = tuple[str, bytes, str | None]


@dataclass(frozen=True, slots=True)
class RouteCase:
    app: FastAPI
    path: str
    parts: tuple[MultipartPart, ...]
    calls: Callable[[], tuple[object, ...]]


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


@pytest.fixture(params=["preview", "segment", "evaluate", "export_png", "export_csv"])
def case(request: pytest.FixtureRequest, limits: ResourceLimits) -> RouteCase:
    route = request.param
    if route == "preview":
        translation = preview.TranslationDouble()
        return RouteCase(
            create_app(limits, translation=translation),
            "/api/v1/previsualizar",
            (
                ("image", preview._CONTENT, "fixture.bin"),
                ("request", preview._request().encode(), None),
            ),
            lambda: tuple(translation.calls),
        )
    if route == "segment":
        calls: list[str] = []
        return RouteCase(
            create_app(limits, segmentation=segmentacion._config(calls)),
            "/api/v1/segmentar",
            (
                ("image", segmentacion._CONTENT, "fixture.bin"),
                ("request", json.dumps(segmentacion._request()).encode(), None),
            ),
            lambda: tuple(calls),
        )
    if route == "evaluate":
        payload = evaluacion._request()
        config, reference_reader, metrics = evaluacion._config(payload, limits)
        return RouteCase(
            create_app(limits, evaluation=config),
            "/api/v1/evaluar",
            (
                ("image", evaluacion._IMAGE, "fixture.bin"),
                ("reference", evaluacion._REFERENCE, "reference.bin"),
                ("request", json.dumps(payload).encode(), None),
            ),
            lambda: (*reference_reader.calls, metrics.calls),
        )
    config_export, numeric, png = exportacion._config(limits)
    parts: tuple[MultipartPart, ...] = (
        ("request", json.dumps(exportacion.csv_request()).encode(), None),
    )
    if route == "export_png":
        parts = (
            ("image", exportacion._CONTENT, "fixture.bin"),
            ("request", json.dumps(exportacion.png_request()).encode(), None),
        )
    return RouteCase(
        create_app(limits, exportation=config_export),
        "/api/v1/exportar",
        parts,
        lambda: (*png.calls, numeric.calls),
    )


def _part(name: str, data: bytes, filename: str | None) -> bytes:
    disposition = f'Content-Disposition: form-data; name="{name}"'
    if filename is not None:
        disposition += f'; filename="{filename}"'
    return b"--" + _BOUNDARY + b"\r\n" + disposition.encode() + b"\r\n\r\n" + data + b"\r\n"


def _body(case: RouteCase, tail: bytes = b"--\r\n") -> bytes:
    return b"".join(_part(*part) for part in case.parts) + b"--" + _BOUNDARY + tail


def _post(
    client: TestClient, case: RouteCase, body: bytes, media: str = _MEDIA_TYPE
) -> httpx.Response:
    return client.post(case.path, content=body, headers={"Content-Type": media})


@pytest.mark.parametrize(
    "tail,media",
    [
        (b"--\r\n", _MEDIA_TYPE),
        (b"--", 'multipart/form-data; boundary="nv-integrity-fixture"'),
    ],
)
def test_multipart_completo(case: RouteCase, tail: bytes, media: str) -> None:
    before = case.calls()
    with TestClient(case.app) as client:
        response = _post(client, case, _body(case, tail), media)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert before != case.calls()


@pytest.mark.parametrize(
    "tail",
    [b"\r\n", b"-", b'\r\nContent-Disposition: form-data; name="extra"\r\n'],
    ids=["parte_abierta", "cierre_truncado", "cabecera_incompleta"],
)
def test_multipart_incompleto_rechazado_sin_proveedores(case: RouteCase, tail: bytes) -> None:
    before = case.calls()
    with TestClient(case.app) as client:
        response = _post(client, case, _body(case, tail))
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "MALFORMED_REQUEST"
        assert response.json()["contract_version"] == "2"
        assert response.headers["cache-control"] == "no-store"
        assert before == case.calls()
        recovery = _post(client, case, _body(case))
        assert recovery.status_code == 200, recovery.text
    assert before != case.calls()


def test_multipart_cabecera_invalida_recupera_cupo(case: RouteCase) -> None:
    before = case.calls()
    body = _part(*case.parts[0]) + b"--" + _BOUNDARY + b"\r\n@invalid-header\r\n"
    with TestClient(case.app) as client:
        response = _post(client, case, body)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "MALFORMED_REQUEST"
        assert before == case.calls()
        assert _post(client, case, _body(case)).status_code == 200


def test_marcador_dentro_de_archivo_no_es_cierre(limits: ResourceLimits) -> None:
    translation = preview.TranslationDouble()
    content = b"\x00\xffdata--" + _BOUNDARY + b"--"
    case = RouteCase(
        create_app(limits, translation=translation),
        "/api/v1/previsualizar",
        (("request", preview._request().encode(), None), ("image", content, "fixture.bin")),
        lambda: tuple(translation.calls),
    )
    with TestClient(case.app) as client:
        # El marcador sin CRLF dentro del binario no cierra el multipart.
        response = _post(client, case, _body(case, b"\r\n"))
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "MALFORMED_REQUEST"
        assert not translation.calls
        assert _post(client, case, _body(case)).status_code == 200


@pytest.mark.parametrize(
    "warnings,expected",
    [
        ((), []),
        (("CONSTANT_INTENSITY",), ["CONSTANT_INTENSITY"]),
        ((_PRIVATE,), ["PREVIEW_WARNING"]),
        (
            ("CONSTANT_INTENSITY", _PRIVATE, "otro detalle privado"),
            ["CONSTANT_INTENSITY", "PREVIEW_WARNING", "PREVIEW_WARNING"],
        ),
    ],
)
def test_preview_solo_advertencias_publicas(
    warnings: tuple[str, ...], expected: list[str], limits: ResourceLimits
) -> None:
    class WarningDouble(preview.TranslationDouble):
        def previsualizar(self, data: DecodedData) -> PreviewData:
            return replace(super().previsualizar(data), warnings=warnings)

    with TestClient(create_app(limits, translation=WarningDouble())) as client:
        response = preview._post(client)
    assert response.status_code == 200, response.text
    assert response.json()["warnings"] == expected
    assert _PRIVATE not in response.text
    assert "otro detalle privado" not in response.text
