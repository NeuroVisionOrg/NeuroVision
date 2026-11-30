"""PL05.2a.2: evaluar y exportar ejecuciones de los ejemplos HTTP anteriores."""

import json
from base64 import b64decode, b64encode
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from capa_2_control.api.app import create_app
from capa_2_control.api.dto_evaluacion import MetricsDTO
from capa_2_control.api.dto_snapshot import RunSnapshotDTO
from capa_2_control.api.errores import ErrorDTO
from capa_2_control.api.evaluacion import ConfiguracionEvaluacionHTTP
from capa_2_control.api.exportacion import ConfiguracionExportacionHTTP
from capa_2_control.casos_uso.evaluacion import EvaluationOperations
from capa_2_control.casos_uso.exportacion import ProcessedExportOperations
from capa_2_control.recursos import ResourceLimits
from contratos.servicios import ExportResult
from tests.integration.test_fixtures_http_v2 import generar_ejemplos as generar_segmentacion
from tests.unit.test_evaluacion_resultados import (
    _REFERENCE,
    MetricsDouble,
    ReferenceDouble,
)
from tests.unit.test_evaluacion_resultados import (
    _parse as parse_evaluation,
)
from tests.unit.test_exportacion_imagen import ServiceDouble as PNGDouble
from tests.unit.test_exportacion_numerica import ExportDouble


@dataclass(frozen=True, slots=True)
class CasoResultado:
    nombre: str
    origen: str
    operacion: str
    variante: str = ""
    http_status: int = 200
    error: str | None = None


_CASOS = (
    CasoResultado("evaluate_2d", "segment_2d_ok", "evaluate"),
    CasoResultado("evaluate_3d", "segment_3d_partial", "evaluate"),
    CasoResultado("evaluate_3d_other_omega", "segment_3d_omega", "evaluate"),
    CasoResultado(
        "evaluate_unconfirmed",
        "segment_2d_ok",
        "evaluate",
        "unconfirmed",
        422,
        "INVALID_REFERENCE",
    ),
    CasoResultado(
        "evaluate_wrong_reference",
        "segment_3d_partial",
        "evaluate",
        "reference",
        422,
        "INVALID_REFERENCE",
    ),
    CasoResultado(
        "evaluate_not_converged", "segment_2d_max", "evaluate", "", 422, "INVALID_RESULT"
    ),
    CasoResultado("csv_with_metrics", "segment_2d_ok", "csv", "metrics"),
    CasoResultado("csv_no_mask", "segment_3d_partial", "csv", "omit_mask"),
    CasoResultado("csv_max_iterations", "segment_2d_max", "csv"),
    CasoResultado("csv_initial_failure", "segment_3d_initial_failure", "csv"),
    CasoResultado(
        "csv_wrong_run_metrics",
        "segment_3d_omega",
        "csv",
        "wrong_metrics",
        422,
        "INVALID_RESULT",
    ),
    CasoResultado("png_2d", "segment_2d_ok", "png"),
    CasoResultado("png_3d", "segment_3d_partial", "png"),
    CasoResultado(
        "png_3d_outside_roi",
        "segment_3d_partial",
        "png",
        "outside",
        422,
        "EXPORT_NOT_AVAILABLE",
    ),
    CasoResultado("png_wrong_original", "segment_2d_ok", "png", "image", 422, "INPUT_MISMATCH"),
    CasoResultado("png_not_converged", "segment_2d_max", "png", "", 422, "INVALID_RESULT"),
)


@dataclass(slots=True)
class DoblesResultados:
    translation: ReferenceDouble
    metrics: MetricsDouble
    numeric: ExportDouble
    png: PNGDouble


def _limites() -> ResourceLimits:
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


def _snapshot(source: dict[str, Any]) -> dict[str, Any]:
    """Proyecta solo los campos del snapshot, sin inventar una ejecucion."""
    body = source["response"]["body"]
    result = {key: deepcopy(body[key]) for key in RunSnapshotDTO.model_fields}
    RunSnapshotDTO.model_validate_json(json.dumps(result), strict=True)
    return result


def _evaluacion(source: dict[str, Any]) -> dict[str, Any]:
    snapshot = _snapshot(source)
    mode = snapshot["geometry"]["mode"]
    return {
        "contract_version": "2",
        "snapshot": snapshot,
        "reference_policy": "BRISC_BIN_128" if mode == "2d" else "ITKSNAP_LABEL_2",
        "association": {
            "input_id": snapshot["input_id"],
            "reference_id": sha256(_REFERENCE).hexdigest(),
            "evidence": "manifest",
            "confirmed": True,
            "authorized_use": True,
        },
    }


def _archivo(content: bytes, filename: str) -> dict[str, str]:
    return {
        "filename": filename,
        "media_type": "application/octet-stream",
        "content_utf8": content.decode("ascii"),
    }


def _peticion(
    caso: CasoResultado, source: dict[str, Any], anteriores: dict[str, Any]
) -> dict[str, Any]:
    image = deepcopy(source["multipart"]["image"])
    snapshot = _snapshot(source)
    if caso.operacion == "evaluate":
        payload = _evaluacion(source)
        if caso.variante == "unconfirmed":
            payload["association"]["confirmed"] = False
        reference = _REFERENCE + b"!" if caso.variante == "reference" else _REFERENCE
        return {
            "request": payload,
            "image": image,
            "reference": _archivo(reference, "fixture-reference.bin"),
        }
    payload = {
        "contract_version": "2",
        "snapshot": snapshot,
        "export_kind": "numeric_csv" if caso.operacion == "csv" else "processed_png",
    }
    if caso.operacion == "csv":
        if caso.variante == "omit_mask":
            snapshot["reconstruction"].update(mask=None, boundary_mask=None)
        elif caso.variante in {"metrics", "wrong_metrics"}:
            origin = "evaluate_2d" if caso.variante == "metrics" else "evaluate_3d"
            payload["metrics"] = deepcopy(anteriores[origin]["response"]["body"])
        return {"request": payload}
    if snapshot["geometry"]["mode"] == "3d":
        roi = snapshot["roi"]
        payload["slice_index"] = roi["k_max"] if caso.variante == "outside" else roi["k_min"]
    if caso.variante == "image":
        image["content_utf8"] += "!"
    return {"request": payload, "image": image}


def _respuesta(response: httpx.Response) -> dict[str, Any]:
    headers = {
        "content-type": response.headers["content-type"],
        "cache-control": response.headers["cache-control"],
    }
    if response.headers["content-type"] == "application/json":
        return {"status": response.status_code, "headers": headers, "body": response.json()}
    headers.update(
        {
            "content-disposition": response.headers["content-disposition"],
            "content-length": response.headers["content-length"],
        }
    )
    return {
        "status": response.status_code,
        "headers": headers,
        "body_base64": b64encode(response.content).decode("ascii"),
    }


def _configurar(
    source: dict[str, Any], originales: dict[str, Any], limits: ResourceLimits
) -> tuple[FastAPI, DoblesResultados]:
    run = source["response"]["body"]
    mode = run["geometry"]["mode"]
    # Usar un snapshot valido del mismo modo, incluso para peticiones invalidas.
    valid = originales["segment_2d_ok" if mode == "2d" else "segment_3d_partial"]
    translation = ReferenceDouble(parse_evaluation(_evaluacion(valid), limits))
    metrics = MetricsDouble(translation)
    # CSV minimo de transporte, deliberadamente no es el formato final de Servicios.
    content = f"run_id,status\r\n{run['run_id']},{run['solver']['status']}\r\n".encode()
    numeric = ExportDouble(ExportResult("fixture.csv", "text/csv", content))
    png = PNGDouble([])
    app = create_app(
        limits,
        evaluation=ConfiguracionEvaluacionHTTP(
            operaciones=EvaluationOperations(translation=translation, services=metrics),
            geometry_atol_mm=0.0,
        ),
        exportation=ConfiguracionExportacionHTTP(
            numeric=numeric,
            processed=ProcessedExportOperations(translation=translation, services=png),
            geometry_atol_mm=0.0,
        ),
    )
    return app, DoblesResultados(translation, metrics, numeric, png)


def _post(app: FastAPI, path: str, multipart: dict[str, Any]) -> httpx.Response:
    files: list[tuple[str, tuple[None, str] | tuple[str, bytes, str]]] = [
        ("request", (None, json.dumps(multipart["request"])))
    ]
    for field in ("image", "reference"):
        if field in multipart:
            file = multipart[field]
            attachment = (
                file["filename"],
                file["content_utf8"].encode("ascii"),
                file["media_type"],
            )
            files.append((field, attachment))
    with TestClient(app) as client:
        return client.post(path, files=files)


def _verificar_llamadas(
    caso: CasoResultado, response: httpx.Response, doubles: DoblesResultados, run: dict[str, Any]
) -> None:
    # No hay operaciones de segmentacion ni solver inyectados en esta aplicacion.
    expected = caso.http_status == 200
    assert response.status_code == caso.http_status, response.text
    assert doubles.metrics.calls == int(expected and caso.operacion == "evaluate")
    assert doubles.numeric.calls == int(expected and caso.operacion == "csv")
    assert doubles.png.calls == (["export"] if expected and caso.operacion == "png" else [])
    if not expected:
        return
    if caso.operacion == "evaluate":
        assert doubles.translation.calls == ["leer", "preview", "reference"]
    elif caso.operacion == "png":
        assert doubles.translation.calls == ["leer", "preview"]
        assert doubles.png.result is not None and response.content == doubles.png.result.content
    else:
        assert not doubles.translation.calls and response.content == doubles.numeric.result.content
        data = doubles.numeric.data
        assert data is not None
        assert str(data.run_id) == run["run_id"]
        assert data.diagnostic.status.value == run["solver"]["status"]
        assert (data.metrics is not None) == (caso.variante == "metrics")


def _capturar(
    caso: CasoResultado,
    originales: dict[str, Any],
    anteriores: dict[str, Any],
    limits: ResourceLimits,
) -> dict[str, Any]:
    source = originales[caso.origen]
    app, doubles = _configurar(source, originales, limits)
    multipart = _peticion(caso, source, anteriores)
    path = "/api/v1/evaluar" if caso.operacion == "evaluate" else "/api/v1/exportar"
    response = _post(app, path, multipart)
    _verificar_llamadas(caso, response, doubles, source["response"]["body"])
    return {
        "name": caso.nombre,
        "source_example": caso.origen,
        "path": path,
        "method": "POST",
        "multipart": multipart,
        "response": _respuesta(response),
    }


def generar_ejemplos(*, limits: ResourceLimits | None = None) -> dict[str, Any]:
    """Paquete conjunto PL05.2a; mantiene las identidades del primer incremento."""
    initial = generar_segmentacion(limits=limits)
    result_limits = _limites() if limits is None else limits
    originales = {item["name"]: item for item in initial["examples"]}
    anteriores: dict[str, Any] = {}
    for caso in _CASOS:
        anteriores[caso.nombre] = _capturar(caso, originales, anteriores, result_limits)
    return {
        **initial,
        "scope": "PL05.2a.1+PL05.2a.2",
        "notice": (
            "Control HTTP real con dobles; CSV y PNG son fixtures de transporte, "
            "no resultados reales."
        ),
        "examples": [*originales.values(), *anteriores.values()],
    }


@pytest.fixture(scope="module")
def ejemplos() -> dict[str, Any]:
    return {item["name"]: item for item in generar_ejemplos()["examples"]}


@pytest.mark.parametrize("caso", _CASOS, ids=lambda caso: caso.nombre)
def test_resultado_http(caso: CasoResultado, ejemplos: dict[str, Any]) -> None:
    example = ejemplos[caso.nombre]
    response = example["response"]
    request = example["multipart"]["request"]
    assert response["status"] == caso.http_status
    assert response["headers"]["cache-control"] == "no-store"
    assert example["source_example"] == caso.origen
    if caso.error is not None:
        assert response["headers"]["content-type"] == "application/json"
        error = ErrorDTO.model_validate_json(json.dumps(response["body"]), strict=True)
        assert error.error.code == caso.error
        assert str(error.error.request_id) == request["snapshot"]["request_id"]
    elif caso.operacion == "evaluate":
        dto = MetricsDTO.model_validate_json(json.dumps(response["body"]), strict=True)
        assert str(dto.run_id) == request["snapshot"]["run_id"]
        assert dto.reference_id == request["association"]["reference_id"]
        assert dto.domain == "roi"
        assert dto.dice == pytest.approx(2 / 3) and dto.iou == pytest.approx(0.5)
        assert dto.volume_mm3 is None
    else:
        _verificar_binario(caso, example)


def _verificar_binario(caso: CasoResultado, example: dict[str, Any]) -> None:
    response = example["response"]
    request = example["multipart"]["request"]
    assert "body" not in response
    binary = b64decode(response["body_base64"], validate=True)
    assert len(binary) == int(response["headers"]["content-length"])
    if caso.operacion == "csv":
        assert response["headers"]["content-type"] == "text/csv; charset=utf-8"
        assert response["headers"]["content-disposition"] == 'attachment; filename="fixture.csv"'
        assert request["snapshot"]["run_id"] in binary.decode("utf-8")
        assert set(example["multipart"]) == {"request"}
    else:
        assert response["headers"]["content-type"] == "image/png"
        run_id = request["snapshot"]["run_id"]
        suffix = f"-k{request['slice_index']}" if "slice_index" in request else ""
        assert response["headers"]["content-disposition"] == (
            f'attachment; filename="segmentation-{run_id}{suffix}.png"'
        )
        geometry = request["snapshot"]["geometry"]
        shape = geometry["work_shape"]
        expected = (shape[1], shape[0]) if geometry["mode"] == "2d" else (shape[0], shape[1])
        with Image.open(BytesIO(binary)) as image:
            image.load()
            assert image.size == expected


def test_paquete_reproducible() -> None:
    assert generar_ejemplos() == generar_ejemplos()


def test_snapshots_y_metricas_de_la_ejecucion_seleccionada(ejemplos: dict[str, Any]) -> None:
    for caso in _CASOS:
        example = ejemplos[caso.nombre]
        snapshot = example["multipart"]["request"]["snapshot"]
        original = _snapshot(ejemplos[caso.origen])
        if caso.variante == "omit_mask":
            original["reconstruction"].update(mask=None, boundary_mask=None)
        assert snapshot == original
        assert not {"mesh", "graph", "errors", "warnings"} & snapshot.keys()
    csv_request = ejemplos["csv_with_metrics"]["multipart"]["request"]
    assert csv_request["metrics"] == ejemplos["evaluate_2d"]["response"]["body"]
    wrong = ejemplos["csv_wrong_run_metrics"]["multipart"]["request"]
    assert wrong["metrics"]["run_id"] != wrong["snapshot"]["run_id"]
    assert (
        ejemplos["evaluate_3d"]["response"]["body"]["run_id"]
        != (ejemplos["evaluate_3d_other_omega"]["response"]["body"]["run_id"])
    )


if __name__ == "__main__":
    print(json.dumps(generar_ejemplos(), ensure_ascii=True, indent=2, sort_keys=True))
