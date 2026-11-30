"""Ejemplos HTTP reproducibles de Control (PL05.2a.1), con dobles existentes.

Generar fuera del repositorio: python -m tests.integration.test_fixtures_http_v2
No son imagenes medicas ni evidencia del solver o servicios reales.
"""

import json
from base64 import b64decode
from dataclasses import dataclass
from hashlib import sha256
from struct import unpack
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from capa_2_control.api.app import create_app
from capa_2_control.api.dto_previsualizacion import PreviewDTO
from capa_2_control.api.dto_resultado import RunResultDTO
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP
from capa_2_control.casos_uso import ejecucion_segmentacion
from capa_2_control.casos_uso.ejecucion_segmentacion import OperacionesSegmentacion
from capa_2_control.recursos import ResourceLimits
from contratos.resultados import SolverStatus
from tests.integration.test_segmentacion_http import _CONTENT, _request
from tests.unit.test_ejecucion_segmentacion import NumericalDouble, ServiceDouble, TranslationDouble


@dataclass(frozen=True, slots=True)
class CasoHTTP:
    nombre: str
    modo: str
    preview: bool = False
    omega: float = 1.1
    estado: SolverStatus = SolverStatus.CONVERGED
    fallo_traduccion: str = ""
    fallo_numerico: str = ""
    fallo_malla: str = ""
    fallo_grafica: str = ""
    http_status: int = 200


_CASOS = (
    CasoHTTP("preview_2d", "2d", preview=True),
    CasoHTTP("preview_3d", "3d", preview=True),
    CasoHTTP("segment_2d_ok", "2d"),
    CasoHTTP("segment_3d_partial", "3d"),
    CasoHTTP("segment_3d_omega", "3d", omega=1.5),
    CasoHTTP("segment_2d_max", "2d", estado=SolverStatus.MAX_ITERATIONS),
    CasoHTTP(
        "segment_3d_initial_failure",
        "3d",
        estado=SolverStatus.NUMERICAL_FAILURE,
        fallo_numerico="initial_failure",
        fallo_grafica="unavailable",
    ),
    CasoHTTP("segment_3d_reconstruction_failed", "3d", fallo_traduccion="reconstruction"),
    CasoHTTP(
        "segment_3d_secondary_failed", "3d", fallo_malla="exception", fallo_grafica="exception"
    ),
    CasoHTTP("segment_2d_invalid_omega", "2d", omega=2.0, http_status=422),
)


def _limites() -> ResourceLimits:
    """Presupuestos de los ejemplos, no configuracion del producto."""
    return ResourceLimits(
        max_request_bytes=8192,
        max_file_bytes=128,
        max_json_bytes=2048,
        max_decompressed_bytes=512,
        max_axis_length=8,
        max_domain_elements=64,
        max_roi_elements=16,
        max_unknowns=14,
        max_seeds=8,
        max_iterations=10,
        max_array_bytes=128,
        max_response_bytes=4096,
        max_concurrent_requests=1,
    )


def _configurar(caso: CasoHTTP) -> ConfiguracionSegmentacionHTTP:
    calls: list[str] = []
    return ConfiguracionSegmentacionHTTP(
        operaciones=OperacionesSegmentacion(
            TranslationDouble(calls, caso.fallo_traduccion),
            NumericalDouble(calls, caso.estado, caso.fallo_numerico),
            ServiceDouble(calls, caso.fallo_malla, caso.fallo_grafica),
        ),
        probability_atol=0.0,
        mesh_atol_mm=0.0,
    )


def capturar(caso: CasoHTTP, *, limits: ResourceLimits | None = None) -> dict[str, Any]:
    """Captura el JSON exacto en significado, sin editar los DTO de salida."""
    ordinal = _CASOS.index(caso) + 1
    request_id = UUID(int=ordinal, version=4)
    run_id = UUID(int=100 + ordinal, version=4)
    content = _CONTENT + b": " + caso.modo.encode("ascii")
    filename = f"fixture-{caso.modo}.bin"
    request: dict[str, Any]
    if caso.preview:
        path = "/api/v1/previsualizar"
        request = {"contract_version": "2", "mode": caso.modo}
    else:
        path = "/api/v1/segmentar"
        request = _request(caso.modo)
        request["request_id"] = str(request_id)
        request["input_id"] = sha256(content).hexdigest()
        request["solver"]["omega"] = caso.omega
    app = create_app(_limites() if limits is None else limits, segmentation=_configurar(caso))
    # Solo se fija el UUID de ejecucion. El endpoint y sus serializadores son reales.
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(ejecucion_segmentacion, "uuid4", lambda: run_id)
        with TestClient(app) as client:
            response = client.post(
                path,
                files={"image": (filename, content, "application/octet-stream")},
                data={"request": json.dumps(request)},
            )
    return {
        "name": caso.nombre,
        "path": path,
        "method": "POST",
        "multipart": {
            "image": {
                "filename": filename,
                "media_type": "application/octet-stream",
                "content_utf8": content.decode("ascii"),
            },
            "request": request,
        },
        "response": {
            "status": response.status_code,
            "headers": {
                "content-type": response.headers["content-type"],
                "cache-control": response.headers["cache-control"],
            },
            "body": response.json(),
        },
    }


def generar_ejemplos(*, limits: ResourceLimits | None = None) -> dict[str, Any]:
    """No escribe archivos ni requiere una API en ejecucion."""
    return {
        "format": "neurovision-http-examples-v1",
        "contract_version": "2",
        "scope": "PL05.2a.1",
        "notice": "Control HTTP real con dobles; no son resultados de segmentacion real.",
        "examples": [capturar(caso, limits=limits) for caso in _CASOS],
    }


@pytest.mark.parametrize("caso", _CASOS, ids=lambda caso: caso.nombre)
def test_ejemplo_http_reproducible(caso: CasoHTTP) -> None:
    example = capturar(caso)
    assert example == capturar(caso)
    response = example["response"]
    assert response["status"] == caso.http_status
    assert response["headers"] == {
        "content-type": "application/json",
        "cache-control": "no-store",
    }
    body = response["body"]
    assert body["contract_version"] == "2"
    request = example["multipart"]["request"]
    if caso.http_status != 200:
        assert body["error"]["code"] == "INVALID_SOLVER_CONFIG"
        assert body["error"]["request_id"] is None
        return
    if caso.preview:
        PreviewDTO.model_validate_json(json.dumps(body), strict=True)
        assert body["geometry"]["mode"] == caso.modo
        assert body["view"]["shape"] == body["geometry"]["work_shape"]
        return
    RunResultDTO.model_validate_json(json.dumps(body), strict=True)
    assert body["request_id"] == request["request_id"]
    assert body["input_id"] == request["input_id"]
    assert body["effective_solver"]["omega"] == caso.omega
    assert body["solver"]["status"] == caso.estado.value
    assert "solution" not in body["solver"]


def test_ejemplos_de_fallos_conservan_nulos_y_estados() -> None:
    examples = {item["name"]: item["response"]["body"] for item in generar_ejemplos()["examples"]}
    failure = examples["segment_3d_initial_failure"]
    assert failure["solver"]["residual_history"] == []
    assert failure["solver"]["initial_residual"] is None
    assert failure["solver"]["final_residual"] is None
    assert failure["solver"]["failed_at_sweep"] is None
    assert failure["reconstruction"]["mask"] is None
    assert failure["mesh"]["status"] == "NOT_RUN"
    assert failure["graph"]["status"] == "UNAVAILABLE"
    maximum = examples["segment_2d_max"]
    assert maximum["reconstruction"]["status"] == "NOT_RUN"
    assert maximum["reconstruction"]["mask"] is None
    assert maximum["mesh"]["status"] == "NOT_APPLICABLE"
    failed = examples["segment_3d_reconstruction_failed"]
    assert failed["solver"]["status"] == "CONVERGED"
    assert failed["reconstruction"]["status"] == "FAILED"
    assert failed["mesh"]["status"] == "NOT_RUN"
    secondary = examples["segment_3d_secondary_failed"]
    assert secondary["reconstruction"]["status"] == "OK"
    assert secondary["reconstruction"]["mask"] is not None
    assert secondary["mesh"]["status"] == "FAILED"
    assert secondary["graph"]["status"] == "FAILED"


def test_identidades_y_coordenadas_de_ejemplos() -> None:
    examples = {item["name"]: item["response"]["body"] for item in generar_ejemplos()["examples"]}
    preview_2d = examples["preview_2d"]
    preview_3d = examples["preview_3d"]
    run_2d = examples["segment_2d_ok"]
    run_3d = examples["segment_3d_partial"]
    for preview, run in ((preview_2d, run_2d), (preview_3d, run_3d)):
        assert preview["geometry"] == run["geometry"]
        assert preview["input_id"] == run["input_id"]
        assert preview["preparation_version"] == run["preparation_version"]
    assert preview_2d["input_id"] != preview_3d["input_id"]
    assert preview_2d["geometry"]["work_shape"] == [3, 4]
    assert preview_3d["geometry"]["work_shape"] == [3, 4, 3]
    assert run_2d["reconstruction"]["mask"]["shape"] == [2, 2]
    assert run_3d["reconstruction"]["mask"]["shape"] == [2, 2, 2]
    assert run_2d["mesh"]["status"] == "NOT_APPLICABLE"
    assert run_3d["mesh"]["status"] == "PARTIAL"
    assert run_3d["reconstruction"]["boundary_mask"] is None
    other = examples["segment_3d_omega"]
    assert run_3d["system_id"] == other["system_id"]
    assert run_3d["run_id"] != other["run_id"]
    assert run_3d["request_id"] != other["request_id"]
    assert run_3d["effective_solver"]["omega"] != other["effective_solver"]["omega"]


def test_ejemplos_transportan_bytes_y_geometria_sin_reinterpretar() -> None:
    run_2d = capturar(_CASOS[2])["response"]["body"]
    run_3d = capturar(_CASOS[3])["response"]["body"]
    for run, expected_size in ((run_2d, 4), (run_3d, 8)):
        mask = run["reconstruction"]["mask"]
        assert mask["dtype"] == "uint8"
        assert mask["order"] == "C" and mask["encoding"] == "base64"
        assert b64decode(mask["data"], validate=True) == bytes(expected_size - 1) + b"\x01"
    geometry = run_3d["geometry"]
    assert geometry["axis_codes"] == ["R", "A", "S"]
    assert geometry["units"] == "mm"
    assert {"H_original", "H_work", "T_work_to_original"} <= geometry.keys()
    mesh = run_3d["mesh"]
    assert mesh["frame"] == "RAS+" and mesh["units"] == "mm"
    assert mesh["vertices"]["dtype"] == "float32_le"
    assert mesh["faces"]["dtype"] == "uint32_le"
    vertices = unpack("<9f", b64decode(mesh["vertices"]["data"], validate=True))
    assert vertices == (1.0, 1.0, 1.0, 2.0, 1.0, 1.0, 1.0, 2.0, 1.0)
    assert unpack("<3I", b64decode(mesh["faces"]["data"], validate=True)) == (0, 1, 2)


if __name__ == "__main__":
    print(json.dumps(generar_ejemplos(), ensure_ascii=True, indent=2, sort_keys=True))
