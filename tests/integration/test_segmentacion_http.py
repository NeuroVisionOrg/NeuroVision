"""Ruta multipart y casos de uso reales de Control con dobles especializados.

No acredita lectura de MRI, Random Walker, SOR ni Marching Cubes reales.
"""

import json
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from threading import Event
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from capa_2_control.api import segmentacion
from capa_2_control.api.app import create_app
from capa_2_control.api.dto_entrada import PreviewRequest
from capa_2_control.api.dto_resultado import RunResultDTO, serializar_run_result_acotado
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP
from capa_2_control.casos_uso.ejecucion_segmentacion import (
    OperacionesSegmentacion,
    ResultadoEjecucion,
)
from capa_2_control.recursos import ResourceLimits
from contratos.admision import DataReadCode, DataReadError
from contratos.datos import DecodedData
from contratos.fallos_segmentacion import (
    MeshError,
    SelectionCode,
    SelectionError,
    SystemBuildCode,
    SystemBuildError,
)
from contratos.reconstruccion import ReconstructionContext
from contratos.resultados import SolverResult, SolverStatus
from contratos.segmentacion import VolumeSegmentationResult
from contratos.servicios import ExportResult, MeshResult
from contratos.sistema import LinearSystem
from contratos.solver import InvalidSolverConfigError, SolverConfig
from tests.unit.test_ejecucion_segmentacion import NumericalDouble, ServiceDouble, TranslationDouble

_PATH = "/api/v1/segmentar"
_PREVIEW = "/api/v1/previsualizar"
_CONTENT = b"synthetic fixture, not a medical image"
_PRIVATE = "fixture-private-message"


@pytest.fixture
def limits() -> ResourceLimits:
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


def _request(mode: str = "2d") -> dict[str, object]:
    data: dict[str, object] = {
        "contract_version": "2",
        "request_id": str(uuid4()),
        "input_id": sha256(_CONTENT).hexdigest(),
        "preparation_version": "fixture-v1",
        "mode": mode,
        "model": {"beta": 2, "threshold": 0.5},
        "solver": {"omega": 1.1, "rtol": 1e-6, "atol": 1e-10, "max_iterations": 10},
    }
    if mode == "2d":
        data.update(
            work_shape=[3, 4],
            roi={"x_min": 1, "y_min": 1, "x_max": 3, "y_max": 3},
            seeds=[
                {"x": 1, "y": 1, "label": "background"},
                {"x": 2, "y": 2, "label": "foreground"},
            ],
        )
    else:
        data.update(
            work_shape=[3, 4, 3],
            roi={"i_min": 1, "j_min": 1, "k_min": 1, "i_max": 3, "j_max": 3, "k_max": 3},
            seeds=[
                {"i": 1, "j": 1, "k": 1, "label": "background"},
                {"i": 2, "j": 2, "k": 2, "label": "foreground"},
            ],
        )
    return data


def _config(
    calls: list[str],
    *,
    status: SolverStatus = SolverStatus.CONVERGED,
    fault: str = "",
    mesh_fault: str = "",
    graph_fault: str = "",
) -> ConfiguracionSegmentacionHTTP:
    return ConfiguracionSegmentacionHTTP(
        operaciones=OperacionesSegmentacion(
            TranslationDouble(calls, fault),
            NumericalDouble(calls, status),
            ServiceDouble(calls, mesh_fault, graph_fault),
        ),
        probability_atol=0.0,
        mesh_atol_mm=0.0,
    )


def _post(
    client: TestClient, data: dict[str, object] | str, *, content: bytes = _CONTENT
) -> httpx.Response:
    return client.post(
        _PATH,
        files={"image": ("fixture-private-name.bin", content, "application/octet-stream")},
        data={"request": json.dumps(data) if isinstance(data, dict) else data},
    )


def _error(response: httpx.Response, status: int, code: str, request_id: object = None) -> None:
    assert response.status_code == status, response.text
    data = response.json()
    assert data["contract_version"] == "2"
    assert data["error"]["code"] == code
    assert data["error"]["request_id"] == request_id
    assert response.headers["cache-control"] == "no-store"
    assert "fixture-private" not in response.text


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_ruta_ejecuta_control_y_serializa_resultado(mode: str, limits: ResourceLimits) -> None:
    calls: list[str] = []
    request = _request(mode)
    with TestClient(create_app(limits, segmentation=_config(calls))) as client:
        response = _post(client, request)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"] == "application/json"
    assert len(response.content) <= limits.max_response_bytes
    result = RunResultDTO.model_validate_json(response.content)
    assert str(result.request_id) == request["request_id"]
    assert result.input_id == request["input_id"]
    assert result.solver.status == SolverStatus.CONVERGED
    assert result.reconstruction.status.value == "OK"
    assert result.reconstruction.mask is not None
    assert b64decode(result.reconstruction.mask.data)[-1] == 1
    assert "solution" not in response.json()["solver"]
    assert "fixture-private" not in response.text
    expected = ["leer", "preview", "preparar", "construir", "resolver", "reconstruir"]
    if mode == "3d":
        expected.append("malla")
        assert result.mesh.status.value == "PARTIAL"
        assert result.reconstruction.boundary_mask is None
    else:
        assert result.mesh.status.value == "NOT_APPLICABLE"
        assert result.reconstruction.boundary_mask is not None
    assert calls == [*expected, "grafica"]


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("status", [SolverStatus.MAX_ITERATIONS, SolverStatus.NUMERICAL_FAILURE])
def test_no_convergencia_devuelve_diagnostico_200(
    mode: str, status: SolverStatus, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    with TestClient(create_app(limits, segmentation=_config(calls, status=status))) as client:
        response = _post(client, _request(mode))
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["solver"]["status"] == status.value
    assert data["reconstruction"]["status"] == "NOT_RUN"
    assert data["reconstruction"]["mask"] is None
    assert data["graph"]["status"] == "OK"
    assert data["mesh"]["status"] == ("NOT_RUN" if mode == "3d" else "NOT_APPLICABLE")
    assert calls == ["leer", "preview", "preparar", "construir", "resolver", "grafica"]


def test_fallo_reconstruccion_devuelve_200(limits: ResourceLimits) -> None:
    calls: list[str] = []
    with TestClient(
        create_app(limits, segmentation=_config(calls, fault="reconstruction"))
    ) as client:
        response = _post(client, _request("3d"))
    assert response.status_code == 200
    data = response.json()
    assert data["solver"]["status"] == "CONVERGED"
    assert data["reconstruction"]["status"] == "FAILED"
    assert data["mesh"]["status"] == "NOT_RUN"
    assert data["graph"]["status"] == "OK"
    assert "malla" not in calls


def test_fallos_secundarios_no_quitan_mascara(limits: ResourceLimits) -> None:
    config = _config([], mesh_fault="exception", graph_fault="exception")
    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, _request("3d"))
    assert response.status_code == 200
    data = response.json()
    assert data["reconstruction"]["status"] == "OK"
    assert data["mesh"]["status"] == "FAILED"
    assert data["graph"]["status"] == "FAILED"


@pytest.mark.parametrize(
    ("field", "value", "status", "code"),
    [
        ("contract_version", "1", 400, "UNSUPPORTED_CONTRACT_VERSION"),
        ("mode", "4d", 400, "MALFORMED_REQUEST"),
        ("private", "fixture-private-message", 400, "MALFORMED_REQUEST"),
        ("model", {"beta": -1, "threshold": 0.5}, 422, "INVALID_MODEL_CONFIG"),
        (
            "solver",
            {"omega": 2, "rtol": 1e-6, "atol": 1e-10, "max_iterations": 10},
            422,
            "INVALID_SOLVER_CONFIG",
        ),
        ("roi", {"x_min": -1, "y_min": 0, "x_max": 2, "y_max": 2}, 422, "INVALID_ROI"),
    ],
)
def test_rechazo_dto_antes_de_lectura(
    field: str, value: object, status: int, code: str, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    with TestClient(create_app(limits, segmentation=_config(calls))) as client:
        response = _post(client, _request() | {field: value})
    _error(response, status, code)
    assert not calls


@pytest.mark.parametrize(
    ("field", "value", "code", "correlated"),
    [
        ("max_request_bytes", 1, "PAYLOAD_LIMIT", False),
        ("max_json_bytes", 1, "PAYLOAD_LIMIT", False),
        ("max_file_bytes", 1, "FILE_TOO_LARGE", True),
        ("max_roi_elements", 1, "ROI_LIMIT", True),
        ("max_unknowns", 1, "ROI_LIMIT", True),
        ("max_seeds", 1, "ROI_LIMIT", True),
        ("max_response_bytes", 1, "PAYLOAD_LIMIT", True),
    ],
)
def test_presupuestos_http(
    field: str, value: int, code: str, correlated: bool, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    request = _request()
    app = create_app(replace(limits, **{field: value}), segmentation=_config(calls))
    with TestClient(app) as client:
        response = _post(client, request)
    _error(response, 413, code, request["request_id"] if correlated else None)
    if field != "max_response_bytes":
        assert not calls
    else:
        assert "resolver" in calls


def test_limite_iteraciones_con_identificador(limits: ResourceLimits) -> None:
    request = _request()
    calls: list[str] = []
    app = create_app(replace(limits, max_iterations=1), segmentation=_config(calls))
    with TestClient(app) as client:
        response = _post(client, request)
    _error(response, 422, "INVALID_SOLVER_CONFIG", request["request_id"])
    assert not calls


@pytest.mark.parametrize("field", ["input_id", "preparation_version", "work_shape"])
def test_cotejo_entrada_rechaza_antes_de_solver(field: str, limits: ResourceLimits) -> None:
    changes: dict[str, object] = {
        "input_id": "0" * 64,
        "preparation_version": "old",
        "work_shape": [4, 4],
    }
    request = _request() | {field: changes[field]}
    calls: list[str] = []
    with TestClient(create_app(limits, segmentation=_config(calls))) as client:
        response = _post(client, request)
    _error(response, 422, "INPUT_MISMATCH", request["request_id"])
    assert "resolver" not in calls
    assert "construir" not in calls
    if field == "input_id":
        assert not calls


@pytest.mark.parametrize("code", list(DataReadCode))
def test_error_lectura_tipado(
    code: DataReadCode, limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: object, **_kwargs: object) -> DecodedData:
        raise DataReadError(code)

    calls: list[str] = []
    config = _config(calls)
    monkeypatch.setattr(config.operaciones.translation, "leer_datos", fail)
    request = _request()
    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, request)
    status = {DataReadCode.UNSUPPORTED_FORMAT: 415, DataReadCode.DECOMPRESSED_LIMIT: 413}
    _error(response, status.get(code, 422), code.value, request["request_id"])
    assert not calls


@pytest.mark.parametrize("code", list(SystemBuildCode))
def test_error_construccion_no_resuelve(
    code: SystemBuildCode, limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise SystemBuildError(code)

    calls: list[str] = []
    config = _config(calls)
    monkeypatch.setattr(config.operaciones.translation, "construir_sistema", fail)
    request = _request()
    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, request)
    _error(response, 422, code.value, request["request_id"])
    assert "resolver" not in calls


def test_umbral_incompatible_con_tolerancia(limits: ResourceLimits) -> None:
    calls: list[str] = []
    config = replace(_config(calls), probability_atol=0.1)
    request = _request() | {"model": {"beta": 0, "threshold": 0.05}}
    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, request)
    _error(response, 422, "INVALID_MODEL_CONFIG", request["request_id"])
    assert not calls


def test_error_config_efectiva_sor(limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_args: object, **_kwargs: object) -> SolverResult:
        raise InvalidSolverConfigError(_PRIVATE)

    config = _config([])
    monkeypatch.setattr(config.operaciones.numerical, "resolver_sor", fail)
    request = _request()
    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, request)
    _error(response, 422, "INVALID_SOLVER_CONFIG", request["request_id"])


@pytest.mark.parametrize("kind", ["runtime", "pydantic"])
def test_errores_internos_no_se_convierten_en_422(
    kind: str,
    limits: ResourceLimits,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail(*_args: object, **_kwargs: object) -> SolverResult:
        if kind == "pydantic":
            PreviewRequest.model_validate_json(json.dumps({"mode": _PRIVATE}))
        raise RuntimeError(_PRIVATE)

    config = _config([])
    monkeypatch.setattr(config.operaciones.numerical, "resolver_sor", fail)
    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, _request())
    _error(response, 500, "INTERNAL_ERROR")
    assert _PRIVATE not in caplog.text
    assert "INTERNAL_ERROR" in caplog.text


@pytest.mark.parametrize(
    "kind",
    [
        "missing_image",
        "missing_request",
        "extra",
        "duplicate_image",
        "duplicate_request",
        "request_file",
        "image_text",
        "invalid_json",
    ],
)
def test_partes_multipart_estrictas(kind: str, limits: ResourceLimits) -> None:
    calls: list[str] = []
    raw = json.dumps(_request())
    image = ("image", ("fixture.bin", _CONTENT))
    request = ("request", (None, raw))
    fields = {
        "missing_image": [request],
        "missing_request": [image],
        "extra": [image, request, ("extra", (None, _PRIVATE))],
        "duplicate_image": [image, image, request],
        "duplicate_request": [image, request, request],
        "request_file": [image, ("request", ("request.json", raw))],
        "image_text": [("image", (None, _PRIVATE)), request],
        "invalid_json": [image, ("request", (None, "{"))],
    }
    with TestClient(create_app(limits, segmentation=_config(calls))) as client:
        response = client.post(_PATH, files=fields[kind])
    _error(response, 400, "MALFORMED_REQUEST")
    assert not calls


@pytest.mark.parametrize("kind", ["not_multipart", "invalid_boundary", "missing_boundary"])
def test_formato_multipart_requerido(kind: str, limits: ResourceLimits) -> None:
    calls: list[str] = []
    with TestClient(create_app(limits, segmentation=_config(calls))) as client:
        if kind == "not_multipart":
            response = client.post(_PATH, json=_request())
        else:
            media_type = "multipart/form-data"
            if kind == "invalid_boundary":
                media_type += "; boundary=valid"
            response = client.post(_PATH, content=b"wrong", headers={"content-type": media_type})
    _error(response, 400, "MALFORMED_REQUEST")
    assert not calls


def test_cupo_compartido_y_liberado_entre_rutas(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered = Event()
    release = Event()
    calls: list[str] = []
    config = _config(calls)
    original = config.operaciones.numerical.resolver_sor

    def block(system: LinearSystem, solver: SolverConfig) -> SolverResult:
        entered.set()
        if not release.wait(timeout=10):
            raise RuntimeError("fixture timeout")
        return original(system, solver)

    monkeypatch.setattr(config.operaciones.numerical, "resolver_sor", block)
    app = create_app(limits, segmentation=config)
    with TestClient(app) as client, ThreadPoolExecutor(1) as pool:
        pending = pool.submit(_post, client, _request())
        try:
            assert entered.wait(timeout=10)
            _error(_post(client, _request()), 503, "RESOURCE_BUSY")
            busy_preview = client.post(
                _PREVIEW,
                files={"image": ("fixture.bin", _CONTENT)},
                data={"request": '{"contract_version":"2","mode":"2d"}'},
            )
            _error(busy_preview, 503, "RESOURCE_BUSY")
        finally:
            release.set()
        assert pending.result(timeout=10).status_code == 200
        assert _post(client, _request()).status_code == 200


def test_cupo_se_libera_despues_de_error(limits: ResourceLimits) -> None:
    config = _config([])
    with TestClient(create_app(limits, segmentation=config)) as client:
        _error(_post(client, "{"), 400, "MALFORMED_REQUEST")
        first = _post(client, _request())
        second = _post(client, _request())
    assert first.status_code == second.status_code == 200
    assert UUID(first.json()["run_id"]) != UUID(second.json()["run_id"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("probability_atol", True),
        ("probability_atol", -0.1),
        ("probability_atol", 0.5),
        ("probability_atol", float("nan")),
        ("mesh_atol_mm", True),
        ("mesh_atol_mm", -0.1),
        ("mesh_atol_mm", float("inf")),
    ],
)
def test_configuracion_explicita_invalida(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=field):
        replace(_config([]), **{field: value})


def test_publicacion_condicional_y_openapi(limits: ResourceLimits) -> None:
    config = _config([])
    assert _PATH not in create_app().openapi()["paths"]
    assert _PATH not in create_app(limits).openapi()["paths"]
    assert _PATH not in create_app(limits, translation=TranslationDouble([])).openapi()["paths"]
    with pytest.raises(ValueError, match="limites explicitos"):
        create_app(segmentation=config)
    with pytest.raises(ValueError, match="misma Traduccion"):
        create_app(limits, translation=TranslationDouble([]), segmentation=config)
    app = create_app(limits, segmentation=config)
    paths = app.openapi()["paths"]
    assert _PREVIEW in paths
    operation = paths[_PATH]["post"]
    assert set(operation["responses"]) == {"200", "400", "413", "415", "422", "503", "500"}
    schema = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert set(schema["required"]) == {"image", "request"}
    assert schema["additionalProperties"] is False
    result_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert "RunResultDTO" in result_schema["$ref"]


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("empty_roi", "INVALID_ROI"),
        ("outside_roi", "INVALID_ROI"),
        ("outside_seed", "SEED_OUT_OF_BOUNDS"),
        ("negative_seed", "SEED_OUT_OF_BOUNDS"),
        ("no_class", "MISSING_SEED_CLASS"),
        ("duplicate", "DUPLICATE_SEEDS"),
        ("no_unknowns", "NO_UNKNOWNS"),
    ],
)
def test_codigos_semanticos_seleccion(
    mode: str, case: str, code: str, limits: ResourceLimits
) -> None:
    request = _request(mode)
    roi = request["roi"]
    seeds = request["seeds"]
    assert isinstance(roi, dict) and isinstance(seeds, list)
    axes = ("x", "y") if mode == "2d" else ("i", "j", "k")
    first = axes[0]
    if case == "empty_roi":
        roi[f"{first}_max"] = roi[f"{first}_min"]
    elif case == "outside_roi":
        roi[f"{first}_max"] = 6
    elif case == "outside_seed":
        seeds[1][first] = 3
    elif case == "negative_seed":
        seeds[1][first] = -1
    elif case == "no_class":
        seeds.pop()
    elif case == "duplicate":
        seeds[1] = seeds[0] | {"label": "foreground"}
    elif case == "no_unknowns":
        for axis in axes[1:]:
            roi[f"{axis}_max"] = 2
            seeds[1][axis] = 1
    calls: list[str] = []
    with TestClient(create_app(limits, segmentation=_config(calls))) as client:
        response = _post(client, request)
    _error(response, 422, code)
    assert response.json()["error"]["stage"] == "selection"
    assert not calls


def test_respuesta_envia_exactamente_bytes_del_serializador(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[bytes] = []

    def capture(
        result: ResultadoEjecucion, limits: ResourceLimits, *, mesh_atol_mm: float
    ) -> bytes:
        body = serializar_run_result_acotado(result, limits, mesh_atol_mm=mesh_atol_mm)
        captured.append(body)
        return body

    monkeypatch.setattr(segmentacion, "serializar_run_result_acotado", capture)
    with TestClient(create_app(limits, segmentation=_config([]))) as client:
        response = _post(client, _request("3d"))
    assert response.status_code == 200
    assert captured == [response.content]
    assert int(response.headers["content-length"]) == len(captured[0])


def test_fallo_interno_de_serializacion_no_es_error_de_entrada(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: object, **_kwargs: object) -> bytes:
        raise SelectionError(SelectionCode.INVALID_ROI, _PRIVATE)

    monkeypatch.setattr(segmentacion, "serializar_run_result_acotado", fail)
    with TestClient(create_app(limits, segmentation=_config([]))) as client:
        response = _post(client, _request())
    _error(response, 500, "INTERNAL_ERROR")


class _MutatingService(ServiceDouble):
    """Inyecta incumplimientos del contrato de no mutacion."""

    def __init__(self, calls: list[str], fault: str, stage: str) -> None:
        super().__init__(calls)
        self.fault = fault
        self.stage = stage
        self.reconstruction: VolumeSegmentationResult | None = None

    def _alterar(self, result: VolumeSegmentationResult) -> None:
        if self.fault == "mask_only":
            result.mask.flat[0] = True
        elif self.fault == "seed":
            result.probability_map.flat[0] = 1.0
            result.mask.flat[0] = True
        elif self.fault == "near_threshold":
            result.probability_map.flat[1] = 0.4000004
            result.mask.flat[1] = True
        elif self.fault == "within_tolerance":
            result.probability_map.flat[1] = 0.40000015
        else:
            assert self.fault == "unknown"
            result.probability_map.flat[1] = 0.8
            result.mask.flat[1] = True

    def generar_malla(self, result: VolumeSegmentationResult) -> MeshResult:
        mesh = super().generar_malla(result)
        self.reconstruction = result
        if self.stage != "graph":
            self._alterar(result)
        if self.stage == "mesh_error":
            raise MeshError("fixture")
        return mesh

    def generar_grafica(self, result: SolverResult) -> ExportResult | None:
        graph = super().generar_grafica(result)
        if self.stage == "graph":
            assert self.reconstruction is not None
            self._alterar(self.reconstruction)
        elif self.stage == "restore":
            assert self.reconstruction is not None
            self.reconstruction.probability_map.flat[1] = 0.4000001
            self.reconstruction.mask.flat[1] = False
        return graph


@pytest.mark.parametrize(
    ("fault", "stage"),
    [
        ("mask_only", "mesh"),
        ("seed", "mesh"),
        ("unknown", "mesh"),
        ("seed", "mesh_error"),
        ("unknown", "graph"),
    ],
)
def test_mutacion_posterior_invalida_reconstruccion(
    fault: str, stage: str, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    original = _config(calls)
    config = replace(
        original,
        operaciones=replace(
            original.operaciones,
            services=_MutatingService(calls, fault, stage),
        ),
    )
    request = _request("3d")

    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, request)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"

    data = response.json()

    assert data["request_id"] == request["request_id"]
    assert data["solver"]["status"] == "CONVERGED"
    assert data["solver"]["final_residual"] == 0.0
    assert data["reconstruction"]["status"] == "FAILED"
    assert data["reconstruction"]["mask"] is None
    assert data["reconstruction"]["boundary_mask"] is None
    assert data["reconstruction"]["touches_boundary"] is None

    assert data["mesh"]["status"] == "NOT_RUN"
    assert data["mesh"]["vertices"] is None
    assert data["mesh"]["faces"] is None
    assert data["graph"]["status"] == "OK"

    assert [error["code"] for error in data["errors"]] == ["RECONSTRUCTION_FAILED"]
    assert "fixture-private" not in response.text
    assert calls[-2:] == ["malla", "grafica"]


class _RoundedTranslation(TranslationDouble):
    """Introduce una diferencia inicial admitida por la tolerancia."""

    def reconstruir(
        self, context: ReconstructionContext, result: SolverResult
    ) -> VolumeSegmentationResult:
        reconstruction = super().reconstruir(context, result)
        assert isinstance(reconstruction, VolumeSegmentationResult)
        reconstruction.probability_map.flat[1] = 0.4000001
        return reconstruction


@pytest.mark.parametrize(
    ("fault", "stage", "mesh_status"),
    [
        ("near_threshold", "mesh", "NOT_RUN"),
        ("near_threshold", "graph", "NOT_RUN"),
        ("within_tolerance", "mesh", "NOT_RUN"),
        ("near_threshold", "restore", "NOT_RUN"),
        ("none", "mesh", "PARTIAL"),
        ("none", "mesh_error", "FAILED"),
    ],
)
def test_tolerancia_positiva_preserva_reconstruccion(
    fault: str, stage: str, mesh_status: str, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    original = _config(calls)

    if fault == "none":
        services = ServiceDouble(
            calls,
            mesh_fault="exception" if stage == "mesh_error" else "",
        )
    else:
        services = _MutatingService(calls, fault, stage)

    config = replace(
        original,
        probability_atol=1e-6,
        operaciones=replace(
            original.operaciones,
            translation=_RoundedTranslation(calls),
            services=services,
        ),
    )

    request = _request("3d")
    request["model"] = {"beta": 2.0, "threshold": 0.4000002}

    with TestClient(create_app(limits, segmentation=config)) as client:
        response = _post(client, request)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"

    data = response.json()
    reconstruction = data["reconstruction"]

    assert data["solver"]["status"] == "CONVERGED"
    assert data["solver"]["final_residual"] == 0.0
    assert data["request_id"] == request["request_id"]
    assert data["graph"]["status"] == "OK"

    if mesh_status == "NOT_RUN":
        assert reconstruction["status"] == "FAILED"
        assert reconstruction["mask"] is None
        assert reconstruction["boundary_mask"] is None
        assert reconstruction["touches_boundary"] is None
        assert data["mesh"]["vertices"] is None
        assert data["mesh"]["faces"] is None
        assert [error["code"] for error in data["errors"]] == ["RECONSTRUCTION_FAILED"]
    else:
        assert reconstruction["status"] == "OK"
        assert b64decode(reconstruction["mask"]["data"]) == bytes([0, 0, 0, 0, 0, 0, 0, 1])

    assert data["mesh"]["status"] == mesh_status
    assert calls[-2:] == ["malla", "grafica"]
    assert "fixture-private" not in response.text
