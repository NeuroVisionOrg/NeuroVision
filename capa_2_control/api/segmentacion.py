"""Frontera HTTP de segmentacion; las operaciones se inyectan al componer."""

from dataclasses import dataclass
from math import isfinite
from typing import BinaryIO

from fastapi import APIRouter, Request
from python_multipart.exceptions import MultipartParseError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import Response

from capa_2_control.api.dto_entrada import SegmentRequest2D, SegmentRequest3D
from capa_2_control.api.dto_resultado import RunResultDTO, serializar_run_result_acotado
from capa_2_control.api.errores import (
    MALFORMED,
    ErrorDTO,
    PublicError,
    RequestContractError,
    error_lectura,
    error_recursos,
    error_seleccion,
    parsear_segmentacion_http,
)
from capa_2_control.api.frontera_http import validar_multipart_completo
from capa_2_control.casos_uso.ejecucion_segmentacion import (
    OperacionesSegmentacion,
    ejecutar_segmentacion,
)
from capa_2_control.casos_uso.preparacion_segmentacion import SolicitudSegmentacion
from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.recursos import (
    ProcessingCapacity,
    ResourceLimitError,
    ResourceLimits,
    leer_archivo_acotado,
)
from contratos.admision import DataReadError
from contratos.fallos_segmentacion import SelectionError, SystemBuildCode, SystemBuildError
from contratos.geometria import InputMode
from contratos.solver import InvalidSolverConfigError

_MAX_PROBABILITY_ATOL = 0.5


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfiguracionSegmentacionHTTP:
    """Configuracion del servidor, sin valores de tolerancia inventados."""

    operaciones: OperacionesSegmentacion
    probability_atol: float
    mesh_atol_mm: float

    def __post_init__(self) -> None:
        if (
            isinstance(self.probability_atol, bool)
            or not isfinite(self.probability_atol)
            or not 0 <= self.probability_atol < _MAX_PROBABILITY_ATOL
        ):
            raise ValueError("probability_atol fuera de rango")
        if (
            isinstance(self.mesh_atol_mm, bool)
            or not isfinite(self.mesh_atol_mm)
            or self.mesh_atol_mm < 0
        ):
            raise ValueError("mesh_atol_mm fuera de rango")


_MODEL_ERROR = PublicError(422, "INVALID_MODEL_CONFIG", "model", "Umbral incompatible.")
_SYSTEM_ERRORS = {
    SystemBuildCode.INVALID_WEIGHTS: PublicError(
        422, "INVALID_WEIGHTS", "model", "Pesos del grafo no validos."
    ),
    SystemBuildCode.UNSEEDED_COMPONENT: PublicError(
        422, "UNSEEDED_COMPONENT", "model", "Componente sin conexion a semillas."
    ),
    SystemBuildCode.INVALID_SYSTEM: PublicError(
        422, "INVALID_SYSTEM", "model", "Sistema lineal no admitido."
    ),
}


def _error_ejecucion(
    error: (
        DataReadError
        | InputMismatchError
        | SelectionError
        | SystemBuildError
        | InvalidSolverConfigError
        | ResourceLimitError
    ),
) -> PublicError:
    if isinstance(error, DataReadError):
        return error_lectura(error)
    if isinstance(error, InputMismatchError):
        return PublicError(422, "INPUT_MISMATCH", "input", "Vuelva a previsualizar la entrada.")
    if isinstance(error, SelectionError):
        return error_seleccion(error)
    if isinstance(error, SystemBuildError):
        return _SYSTEM_ERRORS[error.code]
    if isinstance(error, InvalidSolverConfigError):
        return PublicError(422, "INVALID_SOLVER_CONFIG", "solver", "Configuracion SOR no valida.")
    return error_recursos(error)


def _solicitud(dto: SegmentRequest2D | SegmentRequest3D) -> SolicitudSegmentacion:
    return SolicitudSegmentacion(
        request_id=dto.request_id,
        input_id=dto.input_id,
        preparation_version=dto.preparation_version,
        mode=InputMode(dto.mode),
        work_shape=dto.work_shape,
        selection=dto.seleccion(),
        model=dto.model.a_dominio(),
        solver=dto.solver.a_dominio(),
    )


def _procesar(
    stream: BinaryIO, raw: str, limits: ResourceLimits, config: ConfiguracionSegmentacionHTTP
) -> bytes:
    """Valida, lee y ejecuta fuera del event loop. Devuelve los bytes medidos."""
    dto = parsear_segmentacion_http(raw.encode("utf-8"), limits)
    if config.probability_atol >= min(dto.model.threshold, 1 - dto.model.threshold):
        raise RequestContractError(_MODEL_ERROR, dto.request_id)
    try:
        solicitud = _solicitud(dto)
        content = leer_archivo_acotado(stream, limits)
        result = ejecutar_segmentacion(
            content, solicitud, limits, config.operaciones, probability_atol=config.probability_atol
        )
    except (
        DataReadError,
        InputMismatchError,
        SelectionError,
        SystemBuildError,
        InvalidSolverConfigError,
        ResourceLimitError,
    ) as error:
        raise RequestContractError(_error_ejecucion(error), dto.request_id) from None
    try:
        return serializar_run_result_acotado(result, limits, mesh_atol_mm=config.mesh_atol_mm)
    except ResourceLimitError as error:
        raise RequestContractError(error_recursos(error), dto.request_id) from None


def crear_router_segmentacion(
    limits: ResourceLimits, config: ConfiguracionSegmentacionHTTP, capacity: ProcessingCapacity
) -> APIRouter:
    router = APIRouter(tags=["segmentacion"])

    @router.post(
        "/segmentar",
        response_model=RunResultDTO,
        responses={status: {"model": ErrorDTO} for status in (400, 413, 415, 422, 503, 500)},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "multipart/form-data": {
                        "schema": {
                            "type": "object",
                            "required": ["image", "request"],
                            "additionalProperties": False,
                            "properties": {
                                "image": {"type": "string", "format": "binary"},
                                "request": {
                                    "type": "string",
                                    "description": "JSON SegmentRequest v2",
                                },
                            },
                        }
                    }
                },
            }
        },
    )
    async def segmentar(request: Request) -> Response:
        media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if media_type != "multipart/form-data":
            raise RequestContractError(MALFORMED)
        with capacity.ocupar():
            await validar_multipart_completo(request)
            try:
                form = await request.form(
                    max_files=1, max_fields=1, max_part_size=limits.max_request_bytes
                )
            except MultipartParseError:
                raise RequestContractError(MALFORMED) from None
            try:
                if set(form) != {"image", "request"}:
                    raise RequestContractError(MALFORMED)
                image = form["image"]
                raw = form["request"]
                if not isinstance(image, UploadFile) or not isinstance(raw, str):
                    raise RequestContractError(MALFORMED)
                body = await run_in_threadpool(_procesar, image.file, raw, limits, config)
            finally:
                await form.close()
        return Response(content=body, media_type="application/json")

    return router
