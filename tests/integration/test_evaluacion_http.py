"""Evaluacion HTTP real de Control con dobles; no acredita metricas clinicas."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from capa_2_control.api import evaluacion
from capa_2_control.api.app import create_app
from capa_2_control.api.dto_evaluacion import MetricsDTO
from capa_2_control.api.evaluacion import ConfiguracionEvaluacionHTTP
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP
from capa_2_control.casos_uso.ejecucion_segmentacion import OperacionesSegmentacion
from capa_2_control.casos_uso.evaluacion import EvaluationOperations
from capa_2_control.recursos import ResourceLimits
from contratos.resultados import SolverStatus
from tests.integration.test_segmentacion_http import _error
from tests.unit.test_ejecucion_segmentacion import NumericalDouble, ServiceDouble, TranslationDouble
from tests.unit.test_evaluacion_resultados import (
    _IMAGE,
    _REFERENCE,
    _REFERENCE_ID,
    MetricsDouble,
    ReferenceDouble,
    _operations,
    _parse,
    _request,
)

_PATH = "/api/v1/evaluar"
_PREVIEW = "/api/v1/previsualizar"
_SEGMENT = "/api/v1/segmentar"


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
    payload: dict[str, Any],
    limits: ResourceLimits,
    *,
    translation_fault: str = "",
    service_fault: str = "",
) -> tuple[ConfiguracionEvaluacionHTTP, ReferenceDouble, MetricsDouble]:
    operations, translation, services = _operations(
        _parse(payload, limits), translation_fault=translation_fault, service_fault=service_fault
    )
    config = ConfiguracionEvaluacionHTTP(operaciones=operations, geometry_atol_mm=0.0)
    return config, translation, services


def _post(
    client: TestClient,
    payload: dict[str, Any] | str,
    *,
    image: bytes = _IMAGE,
    reference: bytes = _REFERENCE,
) -> httpx.Response:
    return client.post(
        _PATH,
        files={
            "image": ("fixture-private-original.bin", image),
            "reference": ("fixture-private-reference.bin", reference),
        },
        data={"request": json.dumps(payload) if isinstance(payload, dict) else payload},
    )


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_evaluar_http(mode: str, limits: ResourceLimits) -> None:
    payload = _request(mode)
    config, translation, services = _config(payload, limits)
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"] == "application/json"
    dto = MetricsDTO.model_validate_json(response.content, strict=True)
    assert str(dto.run_id) == payload["snapshot"]["run_id"]
    assert dto.reference_id == _REFERENCE_ID and dto.domain == "roi"
    assert dto.mode.value == mode
    assert dto.dice == pytest.approx(2 / 3) and dto.iou == pytest.approx(0.5)
    assert translation.calls == ["leer", "preview", "reference"]
    assert services.calls == 1
    assert not {"mask", "solution", "image", "association"} & response.json().keys()
    assert "fixture-private" not in response.text


@pytest.mark.parametrize(
    "case,code",
    [
        ("version", "UNSUPPORTED_CONTRACT_VERSION"),
        ("snapshot_version", "UNSUPPORTED_CONTRACT_VERSION"),
        ("unknown", "MALFORMED_REQUEST"),
        ("wrong_type", "MALFORMED_REQUEST"),
        ("missing", "MALFORMED_REQUEST"),
    ],
)
def test_esquema_http(case: str, code: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    if case == "version":
        payload["contract_version"] = "1"
    elif case == "snapshot_version":
        payload["snapshot"]["contract_version"] = "1"
    elif case == "unknown":
        payload["private"] = "fixture-private"
    elif case == "wrong_type":
        payload["association"]["confirmed"] = "true"
    else:
        del payload["association"]
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    _error(response, 400, code)
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize("case", ["confirmed", "authorized_use", "association", "policy"])
def test_referencia_semantica(case: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    if case in {"confirmed", "authorized_use"}:
        payload["association"][case] = False
    elif case == "association":
        payload["association"]["input_id"] = "0" * 64
    else:
        payload["reference_policy"] = "ITKSNAP_LABEL_2"
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    _error(response, 422, "INVALID_REFERENCE", payload["snapshot"]["request_id"])
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize("case", ["missing_mask", "not_binary", "invalid_base64", "config"])
def test_resultado_semantico(case: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    snapshot = payload["snapshot"]
    request_id = snapshot["request_id"]
    reconstruction = snapshot["reconstruction"]
    if case == "missing_mask":
        reconstruction.update(mask=None, boundary_mask=None)
    elif case == "not_binary":
        reconstruction["mask"]["data"] = "AAAAAAAC"
    elif case == "invalid_base64":
        reconstruction["mask"]["data"] = "!" * 8
    else:
        snapshot["effective_solver"]["omega"] = 1.3
        request_id = None  # DTO completo no aceptado.
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    _error(response, 422, "INVALID_RESULT", request_id)
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize("status", ["MAX_ITERATIONS", "NUMERICAL_FAILURE"])
def test_no_convergencia_no_admite_evaluacion(status: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    snapshot = payload["snapshot"]
    diagnostic = snapshot["solver"]
    if status == "MAX_ITERATIONS":
        diagnostic.update(
            status=status,
            iterations=3,
            sweeps=3,
            residual_history=[1.0] * 4,
            final_residual=1.0,
        )
    else:
        diagnostic.update(
            status=status,
            iterations=0,
            sweeps=0,
            initial_residual=None,
            final_residual=None,
            residual_history=[],
            failure_code="FIXTURE_FAILURE",
        )
    snapshot["reconstruction"].update(
        status="NOT_RUN", mask=None, boundary_mask=None, touches_boundary=None
    )
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    _error(response, 422, "INVALID_RESULT", snapshot["request_id"])
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize("kind", ["original", "reference", "empty_reference"])
def test_identidades_archivos(kind: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    image = _IMAGE + b"!" if kind == "original" else _IMAGE
    reference = _REFERENCE + b"!" if kind == "reference" else _REFERENCE
    if kind == "empty_reference":
        reference = b""
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload, image=image, reference=reference)
    code = "INPUT_MISMATCH" if kind == "original" else "INVALID_REFERENCE"
    _error(response, 422, code, payload["snapshot"]["request_id"])
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize(
    "fault,status,code,calls",
    [
        ("read_error", 422, "INVALID_IMAGE", ["leer"]),
        ("version", 422, "INPUT_MISMATCH", ["leer", "preview"]),
        ("invalid_reference", 422, "INVALID_REFERENCE", ["leer", "preview", "reference"]),
        ("ref_limit", 413, "DECOMPRESSED_LIMIT", ["leer", "preview", "reference"]),
        ("digest", 500, "INTERNAL_ERROR", ["leer"]),
        ("geometry", 500, "INTERNAL_ERROR", ["leer", "preview", "reference"]),
        ("identity", 500, "INTERNAL_ERROR", ["leer", "preview", "reference"]),
    ],
)
def test_errores_traduccion(
    fault: str, status: int, code: str, calls: list[str], limits: ResourceLimits
) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits, translation_fault=fault)
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    request_id = None if status == 500 else payload["snapshot"]["request_id"]
    _error(response, status, code, request_id)
    assert translation.calls == calls and service.calls == 0


@pytest.mark.parametrize("fault", ["identity", "counts", "exception"])
def test_fallos_servicios(fault: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits, service_fault=fault)
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    _error(response, 500, "INTERNAL_ERROR")
    assert translation.calls == ["leer", "preview", "reference"] and service.calls == 1
    assert "error interno del servicio" not in response.text


def test_value_error_interno_no_es_error_del_cliente(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _request()
    config, _, service = _config(payload, limits)

    def fail(*_args: object) -> None:
        raise ValueError("fixture-private")

    monkeypatch.setattr(service, "calcular_metricas", fail)
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    _error(response, 500, "INTERNAL_ERROR")


@pytest.mark.parametrize("kind", ["body", "json", "image", "reference", "array", "response"])
def test_presupuestos(kind: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    changed = limits
    image, reference = _IMAGE, _REFERENCE
    code = "PAYLOAD_LIMIT"
    if kind == "body":
        changed = replace(limits, max_request_bytes=32)
    elif kind == "json":
        changed = replace(limits, max_json_bytes=32)
    elif kind in {"image", "reference"}:
        code = "FILE_TOO_LARGE"
        if kind == "image":
            image = b"a" * (limits.max_file_bytes + 1)
        else:
            reference = b"a" * (limits.max_file_bytes + 1)
    elif kind == "array":
        changed = replace(limits, max_array_bytes=1)
    else:
        changed = replace(limits, max_response_bytes=1)
    with TestClient(create_app(changed, evaluation=config)) as client:
        response = _post(client, payload, image=image, reference=reference)
    request_id = None if kind in {"body", "json"} else payload["snapshot"]["request_id"]
    _error(response, 413, code, request_id)
    assert (service.calls == 1) == (kind == "response")
    assert bool(translation.calls) == (kind == "response")


@pytest.mark.parametrize(
    "kind",
    [
        "missing_image",
        "missing_reference",
        "missing_request",
        "extra",
        "duplicate_image",
        "duplicate_reference",
        "duplicate_request",
        "image_text",
        "reference_text",
        "request_file",
        "invalid_json",
    ],
)
def test_multipart_estricto(kind: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    raw = json.dumps(payload)
    image = ("image", ("fixture-private.bin", _IMAGE))
    reference = ("reference", ("fixture-private.bin", _REFERENCE))
    request = ("request", (None, raw))
    fields = {
        "missing_image": [reference, request],
        "missing_reference": [image, request],
        "missing_request": [image, reference],
        "extra": [image, reference, request, ("extra", (None, "fixture-private"))],
        "duplicate_image": [image, image, reference, request],
        "duplicate_reference": [image, reference, reference, request],
        "duplicate_request": [image, reference, request, request],
        "image_text": [("image", (None, "fixture-private")), reference, request],
        "reference_text": [image, ("reference", (None, "fixture-private")), request],
        "request_file": [image, reference, ("request", ("request.json", raw))],
        "invalid_json": [image, reference, ("request", (None, "{"))],
    }
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = client.post(_PATH, files=fields[kind])
    _error(response, 400, "MALFORMED_REQUEST")
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize("kind", ["json", "no_boundary", "wrong_boundary"])
def test_tipo_de_cuerpo(kind: str, limits: ResourceLimits) -> None:
    payload = _request()
    config, translation, service = _config(payload, limits)
    with TestClient(create_app(limits, evaluation=config)) as client:
        if kind == "json":
            response = client.post(_PATH, json=payload)
        else:
            media = "multipart/form-data"
            if kind == "wrong_boundary":
                media += "; boundary=expected"
            response = client.post(_PATH, content=b"wrong", headers={"content-type": media})
    _error(response, 400, "MALFORMED_REQUEST")
    assert not translation.calls and service.calls == 0


def test_publicacion_condicional_y_openapi(limits: ResourceLimits) -> None:
    config, _, _ = _config(_request(), limits)
    assert _PATH not in create_app().openapi()["paths"]
    assert _PATH not in create_app(limits).openapi()["paths"]
    with pytest.raises(ValueError, match="limites explicitos"):
        create_app(evaluation=config)
    with pytest.raises(ValueError, match="misma Traduccion"):
        create_app(limits, translation=TranslationDouble([]), evaluation=config)
    paths = create_app(limits, evaluation=config).openapi()["paths"]
    assert _PREVIEW in paths and _SEGMENT not in paths
    operation = paths[_PATH]["post"]
    assert set(operation["responses"]) == {"200", "400", "413", "415", "422", "503", "500"}
    schema = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert set(schema["required"]) == {"image", "reference", "request"}
    assert schema["additionalProperties"] is False
    result_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert "MetricsDTO" in result_schema["$ref"]


@pytest.mark.parametrize("value", [True, -1.0, float("inf"), float("nan")])
def test_tolerancia_servidor_explicita(value: object, limits: ResourceLimits) -> None:
    config, _, _ = _config(_request(), limits)
    with pytest.raises(ValueError, match="geometry_atol_mm"):
        replace(config, geometry_atol_mm=value)


def test_serializacion_exacta(limits: ResourceLimits) -> None:
    payload = _request()
    config, _, _ = _config(payload, limits)
    with TestClient(create_app(limits, evaluation=config)) as client:
        first = _post(client, payload)
    assert first.status_code == 200
    exact = replace(limits, max_response_bytes=len(first.content))
    with TestClient(create_app(exact, evaluation=config)) as client:
        response = _post(client, payload)
    assert response.status_code == 200 and response.content == first.content


def test_fallo_serializacion_no_es_rechazo_de_cliente(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _request()
    config, _, _ = _config(payload, limits)

    def fail(*_args: object) -> bytes:
        raise ValueError("fixture-private")

    monkeypatch.setattr(evaluacion, "serializar_metricas_acotadas", fail)
    with TestClient(create_app(limits, evaluation=config)) as client:
        response = _post(client, payload)
    _error(response, 500, "INTERNAL_ERROR")


class SharedTranslation(ReferenceDouble, TranslationDouble):
    """Doble de los dos puertos; solo se usa evaluacion y bloqueo de cupo."""


def test_cupo_compartido_con_otras_rutas(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _request()
    translation = SharedTranslation(_parse(payload, limits))
    services = MetricsDouble(translation)
    config = ConfiguracionEvaluacionHTTP(
        operaciones=EvaluationOperations(translation=translation, services=services),
        geometry_atol_mm=0.0,
    )
    calls: list[str] = []
    segment = ConfiguracionSegmentacionHTTP(
        operaciones=OperacionesSegmentacion(
            translation, NumericalDouble(calls, SolverStatus.CONVERGED), ServiceDouble(calls)
        ),
        probability_atol=0.0,
        mesh_atol_mm=0.0,
    )
    entered, release = Event(), Event()
    original = services.calcular_metricas

    def block(*args: Any) -> Any:
        entered.set()
        if not release.wait(timeout=10):
            raise RuntimeError("fixture timeout")
        return original(*args)

    monkeypatch.setattr(services, "calcular_metricas", block)
    app = create_app(limits, evaluation=config, segmentation=segment)
    with TestClient(app) as client, ThreadPoolExecutor(1) as pool:
        pending = pool.submit(_post, client, payload)
        try:
            assert entered.wait(timeout=10)
            _error(_post(client, payload), 503, "RESOURCE_BUSY")
            for path in (_PREVIEW, _SEGMENT):
                response = client.post(
                    path,
                    files={"image": ("fixture.bin", _IMAGE)},
                    data={"request": '{"contract_version":"2","mode":"2d"}'},
                )
                _error(response, 503, "RESOURCE_BUSY")
        finally:
            release.set()
        assert pending.result(timeout=10).status_code == 200
        assert _post(client, payload).status_code == 200
    assert not calls


def test_cupo_liberado_despues_de_error(limits: ResourceLimits) -> None:
    payload = _request()
    config, _, _ = _config(payload, limits)
    with TestClient(create_app(limits, evaluation=config)) as client:
        _error(_post(client, "{"), 400, "MALFORMED_REQUEST")
        _error(
            _post(client, payload, reference=b"wrong"),
            422,
            "INVALID_REFERENCE",
            payload["snapshot"]["request_id"],
        )
        assert _post(client, payload).status_code == 200
