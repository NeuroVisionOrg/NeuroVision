"""Frontera HTTP de exportacion con dobles: no acredita render ni CSV real."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile

from capa_2_control.api.app import create_app
from capa_2_control.api.evaluacion import ConfiguracionEvaluacionHTTP
from capa_2_control.api.exportacion import ConfiguracionExportacionHTTP
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP
from capa_2_control.casos_uso.ejecucion_segmentacion import OperacionesSegmentacion
from capa_2_control.casos_uso.evaluacion import EvaluationOperations
from capa_2_control.casos_uso.exportacion import ProcessedExportOperations
from capa_2_control.recursos import ResourceLimits
from contratos.admision import DataReadCode, DataReadError
from contratos.resultados import SolverStatus
from contratos.servicios import ExportResult
from tests.integration.test_evaluacion_http import SharedTranslation
from tests.integration.test_segmentacion_http import _error
from tests.unit.test_ejecucion_segmentacion import NumericalDouble
from tests.unit.test_ejecucion_segmentacion import ServiceDouble as SegmentService
from tests.unit.test_evaluacion_resultados import MetricsDouble
from tests.unit.test_evaluacion_resultados import _parse as parse_evaluation
from tests.unit.test_evaluacion_resultados import _request as evaluation_request
from tests.unit.test_exportacion_imagen import (
    _CONTENT,
    TranslationDouble,
)
from tests.unit.test_exportacion_imagen import (
    ServiceDouble as PNGService,
)
from tests.unit.test_exportacion_imagen import _parse as parse_png
from tests.unit.test_exportacion_imagen import _request as png_request
from tests.unit.test_exportacion_numerica import (
    ExportDouble,
    _failure,
    _metrics,
    _omit_mask,
)
from tests.unit.test_exportacion_numerica import _request as csv_request

_PATH = "/api/v1/exportar"
_PREVIEW = "/api/v1/previsualizar"
_SEGMENT = "/api/v1/segmentar"
_EVALUATE = "/api/v1/evaluar"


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


def _config(
    limits: ResourceLimits, *, mode: str = "2d", fault: str = "", read_fault: str = ""
) -> tuple[ConfiguracionExportacionHTTP, ExportDouble, PNGService]:
    request = parse_png(png_request(mode, 1 if mode == "3d" else None), limits)
    calls: list[str] = []
    numeric = ExportDouble(fault=fault)
    png = PNGService(calls, fault=fault)
    translation = TranslationDouble(request.identity.geometry, calls, fault=read_fault)
    config = ConfiguracionExportacionHTTP(
        numeric=numeric,
        processed=ProcessedExportOperations(translation=translation, services=png),
        geometry_atol_mm=0.0,
    )
    return config, numeric, png


def _post(
    client: TestClient, payload: dict[str, Any] | str, *, image: bytes | None = None
) -> httpx.Response:
    raw = json.dumps(payload) if isinstance(payload, dict) else payload
    files: list[tuple[str, tuple[None, str] | tuple[str, bytes]]] = [("request", (None, raw))]
    if image is not None:
        files.append(("image", ("fixture-private-original.bin", image)))
    return client.post(_PATH, files=files)


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("status", ["CONVERGED", "MAX_ITERATIONS", "NUMERICAL_FAILURE"])
def test_csv_diagnostico(mode: str, status: str, limits: ResourceLimits) -> None:
    payload = csv_request(mode)
    _omit_mask(payload)
    if status == "CONVERGED":
        payload["metrics"] = _metrics(payload)
    else:
        _failure(payload, status)
    config, numeric, png = _config(limits, mode=mode)
    content = "iteración,residuo\r\n0,1\r\n".encode()
    numeric.result = ExportResult("fixture.csv", "text/csv", content)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload)
    assert response.status_code == 200, response.text
    assert response.content == content
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="fixture.csv"'
    assert response.headers["cache-control"] == "no-store"
    assert int(response.headers["content-length"]) == len(content)
    assert numeric.calls == 1 and not png.calls
    assert numeric.max_bytes == limits.max_response_bytes
    assert numeric.data is not None and numeric.data.diagnostic.status == SolverStatus(status)
    assert (numeric.data.metrics is not None) == (status == "CONVERGED")


@pytest.mark.parametrize(("mode", "k"), [("2d", None), ("3d", 1), ("3d", 3)])
def test_png_procesado(mode: str, k: int | None, limits: ResourceLimits) -> None:
    payload = png_request(mode, k)
    config, numeric, png = _config(limits, mode=mode)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload, image=_CONTENT)
    assert response.status_code == 200, response.text
    assert png.result is not None and response.content == png.result.content
    assert response.headers["content-type"] == "image/png"
    name = f"segmentation-{payload['snapshot']['run_id']}" + (f"-k{k}" if k is not None else "")
    assert response.headers["content-disposition"] == f'attachment; filename="{name}.png"'
    assert response.headers["cache-control"] == "no-store"
    assert int(response.headers["content-length"]) == len(response.content)
    assert png.calls == ["leer", "preview", "export"] and numeric.calls == 0
    assert png.data is not None and png.data.slice_index == k
    assert png.max_bytes == limits.max_response_bytes


@pytest.mark.parametrize(
    ("kind", "code"),
    [
        ("version", "UNSUPPORTED_CONTRACT_VERSION"),
        ("snapshot_version", "UNSUPPORTED_CONTRACT_VERSION"),
        ("wrong_kind", "MALFORMED_REQUEST"),
        ("missing_kind", "MALFORMED_REQUEST"),
        ("extra", "MALFORMED_REQUEST"),
        ("wrong_type", "MALFORMED_REQUEST"),
        ("csv_slice", "MALFORMED_REQUEST"),
        ("missing_snapshot", "MALFORMED_REQUEST"),
    ],
)
def test_esquema(kind: str, code: str, limits: ResourceLimits) -> None:
    payload = csv_request()
    if kind == "version":
        payload["contract_version"] = "1"
    elif kind == "snapshot_version":
        payload["snapshot"]["contract_version"] = "1"
    elif kind == "wrong_kind":
        payload["export_kind"] = "fixture-private"
    elif kind == "missing_kind":
        del payload["export_kind"]
    elif kind == "extra":
        payload["extra"] = "fixture-private"
    elif kind == "wrong_type":
        payload["snapshot"]["effective_solver"]["omega"] = "1.1"
    elif kind == "csv_slice":
        payload["slice_index"] = 1
    else:
        del payload["snapshot"]
    config, numeric, png = _config(limits)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload)
    _error(response, 400, code)
    assert numeric.calls == 0 and not png.calls


@pytest.mark.parametrize("kind", ["csv_image", "png_no_image"])
def test_archivo_segun_tipo(kind: str, limits: ResourceLimits) -> None:
    payload = csv_request() if kind == "csv_image" else png_request()
    image = _CONTENT if kind == "csv_image" else None
    config, numeric, png = _config(limits)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload, image=image)
    _error(response, 400, "MALFORMED_REQUEST", payload["snapshot"]["request_id"])
    assert numeric.calls == 0 and not png.calls


@pytest.mark.parametrize("kind", ["config", "not_binary", "metric_run", "metric_failure"])
def test_csv_snapshot_invalido(kind: str, limits: ResourceLimits) -> None:
    payload = csv_request()
    snapshot = payload["snapshot"]
    request_id = snapshot["request_id"]
    if kind == "config":
        snapshot["effective_solver"]["omega"] = 1.3
        request_id = None
    elif kind == "not_binary":
        snapshot["reconstruction"]["mask"]["data"] = "AAAAAAAC"
    else:
        payload["metrics"] = _metrics(payload)
        if kind == "metric_run":
            payload["metrics"]["run_id"] = "00000000-0000-0000-0000-000000000001"
        else:
            _failure(payload, "MAX_ITERATIONS")
    config, numeric, png = _config(limits)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload)
    _error(response, 422, "INVALID_RESULT", request_id)
    assert numeric.calls == 0 and not png.calls


@pytest.mark.parametrize(
    ("kind", "code"),
    [
        ("no_mask", "INVALID_RESULT"),
        ("failure", "INVALID_RESULT"),
        ("2d_slice", "EXPORT_NOT_AVAILABLE"),
        ("3d_no_slice", "EXPORT_NOT_AVAILABLE"),
        ("3d_outside_roi", "EXPORT_NOT_AVAILABLE"),
    ],
)
def test_png_precondiciones(kind: str, code: str, limits: ResourceLimits) -> None:
    mode = "3d" if kind.startswith("3d") else "2d"
    payload = png_request(mode, 0 if kind in {"2d_slice", "3d_outside_roi"} else None)
    if kind == "no_mask":
        _omit_mask(payload)
    elif kind == "failure":
        _failure(payload, "MAX_ITERATIONS")
    config, numeric, png = _config(limits, mode=mode)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload, image=_CONTENT)
    _error(response, 422, code, payload["snapshot"]["request_id"])
    assert numeric.calls == 0 and not png.calls


@pytest.mark.parametrize("kind", ["wrong", "empty", "read", "version", "geometry"])
def test_png_origen(kind: str, limits: ResourceLimits) -> None:
    payload = png_request()
    config, numeric, png = _config(limits, read_fault=kind)
    content = b"different" if kind == "wrong" else b"" if kind == "empty" else _CONTENT
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload, image=content)
    code = "INVALID_IMAGE" if kind == "read" else "INPUT_MISMATCH"
    # Un lector que devuelve una geometria incompatible no acredita identidad.
    _error(response, 422, code, payload["snapshot"]["request_id"])
    assert numeric.calls == 0 and "export" not in png.calls


@pytest.mark.parametrize("kind", ["csv", "png"])
@pytest.mark.parametrize(
    ("fault", "status", "code"),
    [
        ("unavailable", 422, "EXPORT_NOT_AVAILABLE"),
        ("limit", 413, "PAYLOAD_LIMIT"),
    ],
)
def test_fallo_previsto_servicios(
    kind: str, fault: str, status: int, code: str, limits: ResourceLimits
) -> None:
    payload = csv_request() if kind == "csv" else png_request()
    config, numeric, png = _config(limits, fault=fault)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload, image=_CONTENT if kind == "png" else None)
    _error(response, status, code, payload["snapshot"]["request_id"])
    assert numeric.calls == (kind == "csv")
    assert ("export" in png.calls) == (kind == "png")


@pytest.mark.parametrize("fault", ["media", "name", "signature", "truncated", "size"])
def test_png_salida_invalida(fault: str, limits: ResourceLimits) -> None:
    config, _, _ = _config(limits, fault=fault)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, png_request(), image=_CONTENT)
    _error(response, 500, "INTERNAL_ERROR")
    assert "content-disposition" not in response.headers


@pytest.mark.parametrize("fault", ["media", "encoding", "internal"])
def test_csv_salida_invalida(fault: str, limits: ResourceLimits) -> None:
    config, numeric, _ = _config(limits, fault=fault)
    if fault == "media":
        numeric.result = ExportResult("fixture.csv", "image/png", b"invalid")
    elif fault == "encoding":
        numeric.result = ExportResult("fixture.csv", "text/csv", b"\xff")
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, csv_request())
    _error(response, 500, "INTERNAL_ERROR")
    assert "content-disposition" not in response.headers


@pytest.mark.parametrize("kind", ["csv", "png"])
def test_value_error_interno_es_500(
    kind: str, limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, numeric, png = _config(limits)

    def fail(*_args: object, **_kwargs: object) -> None:
        raise ValueError("fixture-private")

    monkeypatch.setattr(
        numeric if kind == "csv" else png,
        "exportar_numerico" if kind == "csv" else "exportar_imagen",
        fail,
    )
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(
            client,
            csv_request() if kind == "csv" else png_request(),
            image=_CONTENT if kind == "png" else None,
        )
    _error(response, 500, "INTERNAL_ERROR")


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("max_request_bytes", 128, "PAYLOAD_LIMIT"),
        ("max_json_bytes", 128, "PAYLOAD_LIMIT"),
        ("max_file_bytes", 1, "FILE_TOO_LARGE"),
        ("max_roi_elements", 3, "ROI_LIMIT"),
        ("max_array_bytes", 2, "PAYLOAD_LIMIT"),
        ("max_decompressed_bytes", 1, "DECOMPRESSED_LIMIT"),
        ("max_response_bytes", 1, "PAYLOAD_LIMIT"),
    ],
)
def test_presupuestos_png(field: str, value: int, code: str, limits: ResourceLimits) -> None:
    config, numeric, png = _config(limits)
    payload = png_request()
    with TestClient(create_app(replace(limits, **{field: value}), exportation=config)) as client:
        response = _post(client, payload, image=_CONTENT)
    request_id = (
        None
        if field in {"max_request_bytes", "max_json_bytes"}
        else payload["snapshot"]["request_id"]
    )
    _error(response, 413, code, request_id)
    assert numeric.calls == 0
    if field != "max_response_bytes":
        assert "export" not in png.calls


@pytest.mark.parametrize("kind", ["csv", "png"])
def test_presupuesto_exacto_respuesta(kind: str, limits: ResourceLimits) -> None:
    config, _, _ = _config(limits)
    payload = csv_request() if kind == "csv" else png_request()
    image = None if kind == "csv" else _CONTENT
    with TestClient(create_app(limits, exportation=config)) as client:
        first = _post(client, payload, image=image)
    assert first.status_code == 200
    exact = replace(limits, max_response_bytes=len(first.content))
    with TestClient(create_app(exact, exportation=config)) as client:
        response = _post(client, payload, image=image)
    assert response.status_code == 200 and response.content == first.content
    too_small = replace(exact, max_response_bytes=len(first.content) - 1)
    with TestClient(create_app(too_small, exportation=config)) as client:
        response = _post(client, payload, image=image)
    _error(response, 413, "PAYLOAD_LIMIT", payload["snapshot"]["request_id"])


@pytest.mark.parametrize(
    "kind",
    [
        "missing_request",
        "extra",
        "duplicate_request",
        "duplicate_image",
        "image_text",
        "request_file",
        "invalid_json",
    ],
)
def test_multipart_estricto(kind: str, limits: ResourceLimits) -> None:
    config, numeric, png = _config(limits)
    raw = json.dumps(png_request())
    image = ("image", ("fixture-private.bin", _CONTENT))
    request = ("request", (None, raw))
    fields = {
        "missing_request": [image],
        "extra": [request, ("extra", (None, "fixture-private"))],
        "duplicate_request": [request, request],
        "duplicate_image": [request, image, image],
        "image_text": [request, ("image", (None, "fixture-private"))],
        "request_file": [("request", ("request.json", raw))],
        "invalid_json": [("request", (None, "{"))],
    }
    with TestClient(create_app(limits, exportation=config)) as client:
        response = client.post(_PATH, files=fields[kind])
    _error(response, 400, "MALFORMED_REQUEST")
    assert numeric.calls == 0 and not png.calls


@pytest.mark.parametrize(
    "media", ["application/json", "multipart/form-data", "multipart/form-data; boundary=expected"]
)
def test_cuerpo_invalido(media: str, limits: ResourceLimits) -> None:
    config, numeric, png = _config(limits)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = client.post(_PATH, content=b"wrong", headers={"content-type": media})
    _error(response, 400, "MALFORMED_REQUEST")
    assert numeric.calls == 0 and not png.calls


def test_publicacion_y_openapi(limits: ResourceLimits) -> None:
    config, _, _ = _config(limits)
    assert _PATH not in create_app().openapi()["paths"]
    assert _PATH not in create_app(limits).openapi()["paths"]
    with pytest.raises(ValueError, match="limites explicitos"):
        create_app(exportation=config)
    other, _, _ = _config(limits)
    with pytest.raises(ValueError, match="misma Traduccion"):
        create_app(limits, exportation=config, translation=other.processed.translation)
    paths = create_app(limits, exportation=config).openapi()["paths"]
    assert _PREVIEW in paths and _SEGMENT not in paths and _EVALUATE not in paths
    operation = paths[_PATH]["post"]
    assert set(operation["responses"]) == {"200", "400", "413", "415", "422", "503", "500"}
    content = operation["responses"]["200"]["content"]
    assert set(content) == {"image/png", "text/csv"}
    assert all(entry["schema"]["format"] == "binary" for entry in content.values())
    schema = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert schema["required"] == ["request"] and schema["additionalProperties"] is False


@pytest.mark.parametrize("value", [True, -1.0, float("inf"), float("nan")])
def test_tolerancia_explicita(value: object, limits: ResourceLimits) -> None:
    config, _, _ = _config(limits)
    with pytest.raises(ValueError, match="geometry_atol_mm"):
        replace(config, geometry_atol_mm=value)


def test_formato_png_de_origen_no_soportado(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, png = _config(limits)
    payload = png_request()

    def fail(*_args: object, **_kwargs: object) -> None:
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)

    monkeypatch.setattr(config.processed.translation, "leer_datos", fail)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, payload, image=_CONTENT)
    _error(response, 415, "UNSUPPORTED_FORMAT", payload["snapshot"]["request_id"])
    assert not png.calls


def test_politica_iteraciones_csv(limits: ResourceLimits) -> None:
    config, numeric, png = _config(limits)
    payload = csv_request()
    with TestClient(create_app(replace(limits, max_iterations=1), exportation=config)) as client:
        response = _post(client, payload)
    _error(response, 422, "INVALID_SOLVER_CONFIG", payload["snapshot"]["request_id"])
    assert numeric.calls == 0 and not png.calls


@pytest.mark.parametrize("fault", ["", "unavailable", "media"])
def test_cierre_de_archivo(
    fault: str, limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _config(limits, fault=fault)
    closed: list[bool] = []
    original = UploadFile.close

    async def close(file: UploadFile) -> None:
        await original(file)
        closed.append(file.file.closed)

    monkeypatch.setattr(UploadFile, "close", close)
    with TestClient(create_app(limits, exportation=config)) as client:
        response = _post(client, png_request(), image=_CONTENT)
    assert response.status_code == {"": 200, "unavailable": 422, "media": 500}[fault]
    assert closed == [True]


def test_cupo_compartido(limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = csv_request()
    translation = SharedTranslation(parse_evaluation(evaluation_request(), limits))
    numeric = ExportDouble()
    png = PNGService([])
    export = ConfiguracionExportacionHTTP(
        numeric=numeric,
        processed=ProcessedExportOperations(translation=translation, services=png),
        geometry_atol_mm=0.0,
    )
    evaluation = ConfiguracionEvaluacionHTTP(
        operaciones=EvaluationOperations(
            translation=translation, services=MetricsDouble(translation)
        ),
        geometry_atol_mm=0.0,
    )
    calls: list[str] = []
    segment = ConfiguracionSegmentacionHTTP(
        operaciones=OperacionesSegmentacion(
            translation, NumericalDouble(calls, SolverStatus.CONVERGED), SegmentService(calls)
        ),
        probability_atol=0.0,
        mesh_atol_mm=0.0,
    )
    entered, release = Event(), Event()
    original = numeric.exportar_numerico

    def block(*args: Any, **kwargs: Any) -> Any:
        entered.set()
        if not release.wait(timeout=10):
            raise RuntimeError("fixture timeout")
        return original(*args, **kwargs)

    monkeypatch.setattr(numeric, "exportar_numerico", block)
    app = create_app(limits, exportation=export, evaluation=evaluation, segmentation=segment)
    with TestClient(app) as client, ThreadPoolExecutor(1) as pool:
        pending = pool.submit(_post, client, payload)
        try:
            assert entered.wait(timeout=10)
            _error(_post(client, payload), 503, "RESOURCE_BUSY")
            for path in (_PREVIEW, _SEGMENT, _EVALUATE):
                response = client.post(
                    path,
                    files={"image": ("fixture.bin", _CONTENT)},
                    data={"request": '{"contract_version":"2","mode":"2d"}'},
                )
                _error(response, 503, "RESOURCE_BUSY")
        finally:
            release.set()
            assert pending.result(timeout=10).status_code == 200
        assert _post(client, payload).status_code == 200
    assert not calls and not png.calls


def test_cupo_liberado_tras_rechazo(limits: ResourceLimits) -> None:
    config, _, _ = _config(limits)
    with TestClient(create_app(limits, exportation=config)) as client:
        _error(_post(client, "{"), 400, "MALFORMED_REQUEST")
        payload = png_request()
        _error(
            _post(client, payload, image=b"wrong"),
            422,
            "INPUT_MISMATCH",
            payload["snapshot"]["request_id"],
        )
        assert _post(client, csv_request()).status_code == 200
