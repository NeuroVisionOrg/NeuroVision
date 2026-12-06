"""Frontera HTTP de evaluacion de resultados existentes, sin resolver SOR."""

from dataclasses import dataclass
from math import isfinite
from typing import BinaryIO

from fastapi import APIRouter, Request
from pydantic import ValidationError
from python_multipart.exceptions import MultipartParseError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import Response

from capa_2_control.api.dto_evaluacion import (
    EvaluationRequest,
    MetricsDTO,
    serializar_metricas_acotadas,
)
from capa_2_control.api.errores import (
    INVALID_REFERENCE,
    INVALID_RESULT,
    MALFORMED,
    ErrorDTO,
    PublicError,
    RequestContractError,
    error_lectura,
    error_recursos,
    error_validacion_resultados,
    validar_json_http,
)
from capa_2_control.api.frontera_http import validar_multipart_completo
from capa_2_control.casos_uso.evaluacion import EvaluationOperations, evaluar_resultado
from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.recursos import (
    ProcessingCapacity,
    ResourceLimitError,
    ResourceLimits,
    leer_archivo_acotado,
)
from contratos.admision import DataReadError
from contratos.fallos_segmentacion import InvalidReferenceError, InvalidResultError


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfiguracionEvaluacionHTTP:
    """Operaciones inyectadas y tolerancia geometrica explicita del servidor."""

    operaciones: EvaluationOperations
    geometry_atol_mm: float

    def __post_init__(self) -> None:
        if (
            isinstance(self.geometry_atol_mm, bool)
            or not isfinite(self.geometry_atol_mm)
            or self.geometry_atol_mm < 0
        ):
            raise ValueError("geometry_atol_mm fuera de rango")


def _error_ejecucion(
    error: (
        DataReadError
        | InputMismatchError
        | InvalidReferenceError
        | InvalidResultError
        | ResourceLimitError
    ),
) -> PublicError:
    if isinstance(error, DataReadError):
        return error_lectura(error)
    if isinstance(error, InputMismatchError):
        return PublicError(
            422, "INPUT_MISMATCH", "input", "El archivo no coincide con el resultado."
        )
    if isinstance(error, InvalidReferenceError):
        return INVALID_REFERENCE
    if isinstance(error, InvalidResultError):
        return INVALID_RESULT
    return error_recursos(error)


def _procesar(
    image: BinaryIO,
    reference: BinaryIO,
    raw: str,
    limits: ResourceLimits,
    config: ConfiguracionEvaluacionHTTP,
) -> bytes:
    """Acota JSON, valida el snapshot y procesa en un hilo de trabajo."""
    content = raw.encode()
    validar_json_http(content, limits)
    try:
        dto = EvaluationRequest.model_validate_json(content, strict=True)
    except ValidationError as error:
        raise RequestContractError(error_validacion_resultados(error)) from None
    request_id = dto.snapshot.request_id
    try:
        solicitud = dto.a_solicitud(limits=limits, geometry_atol_mm=config.geometry_atol_mm)
    except ResourceLimitError as error:
        raise RequestContractError(error_recursos(error), request_id) from None
    except InvalidReferenceError:
        raise RequestContractError(INVALID_REFERENCE, request_id) from None
    except ValueError:
        # Solo durante la conversion de datos reenviados, no al invocar capas.
        raise RequestContractError(INVALID_RESULT, request_id) from None
    try:
        image_content = leer_archivo_acotado(image, limits)
        reference_content = leer_archivo_acotado(reference, limits)
        result = evaluar_resultado(
            image_content, reference_content, solicitud, limits, config.operaciones
        )
    except (
        DataReadError,
        InputMismatchError,
        InvalidReferenceError,
        InvalidResultError,
        ResourceLimitError,
    ) as error:
        raise RequestContractError(_error_ejecucion(error), request_id) from None
    try:
        return serializar_metricas_acotadas(result, limits)
    except ResourceLimitError as error:
        raise RequestContractError(error_recursos(error), request_id) from None


def crear_router_evaluacion(
    limits: ResourceLimits, config: ConfiguracionEvaluacionHTTP, capacity: ProcessingCapacity
) -> APIRouter:
    router = APIRouter(tags=["evaluacion"])

    @router.post(
        "/evaluar",
        response_model=MetricsDTO,
        responses={status: {"model": ErrorDTO} for status in (400, 413, 415, 422, 503, 500)},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "multipart/form-data": {
                        "schema": {
                            "type": "object",
                            "required": ["image", "reference", "request"],
                            "additionalProperties": False,
                            "properties": {
                                "image": {"type": "string", "format": "binary"},
                                "reference": {"type": "string", "format": "binary"},
                                "request": {
                                    "type": "string",
                                    "description": "JSON EvaluationRequest v2",
                                },
                            },
                        }
                    }
                },
            }
        },
    )
    async def evaluar(request: Request) -> Response:
        media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if media_type != "multipart/form-data":
            raise RequestContractError(MALFORMED)
        with capacity.ocupar():
            await validar_multipart_completo(request)
            try:
                form = await request.form(
                    max_files=2, max_fields=1, max_part_size=limits.max_request_bytes
                )
            except MultipartParseError:
                raise RequestContractError(MALFORMED) from None
            try:
                if set(form) != {"image", "reference", "request"}:
                    raise RequestContractError(MALFORMED)
                image = form["image"]
                reference = form["reference"]
                raw = form["request"]
                if not (
                    isinstance(image, UploadFile)
                    and isinstance(reference, UploadFile)
                    and isinstance(raw, str)
                ):
                    raise RequestContractError(MALFORMED)
                body = await run_in_threadpool(
                    _procesar, image.file, reference.file, raw, limits, config
                )
            finally:
                await form.close()
        return Response(content=body, media_type="application/json")

    return router
