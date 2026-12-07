"""Frontera HTTP de exportacion de resultados existentes, sin resolver SOR."""

from dataclasses import dataclass
from math import isfinite
from typing import Annotated, BinaryIO

from fastapi import APIRouter, Request
from pydantic import Field, TypeAdapter, ValidationError
from python_multipart.exceptions import MultipartParseError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import Response

from capa_2_control.api.dto_exportacion import NumericExportRequest, ProcessedImageExportRequest
from capa_2_control.api.errores import (
    EXPORT_NOT_AVAILABLE,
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
from capa_2_control.casos_uso.exportacion import (
    NumericExportOperations,
    ProcessedExportOperations,
    SolicitudExportacionImagen,
    exportar_resultado_imagen,
    exportar_resultado_numerico,
)
from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.recursos import (
    ProcessingCapacity,
    ResourceLimitError,
    ResourceLimits,
    leer_archivo_acotado,
)
from contratos.admision import DataReadError
from contratos.exportacion import NumericExportData
from contratos.fallos_segmentacion import ExportUnavailableError, InvalidResultError
from contratos.servicios import ExportResult

_EXPORT_REQUEST: TypeAdapter[NumericExportRequest | ProcessedImageExportRequest] = TypeAdapter(
    Annotated[
        NumericExportRequest | ProcessedImageExportRequest, Field(discriminator="export_kind")
    ]
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfiguracionExportacionHTTP:
    """Puertos CSV/PNG explicitos y tolerancia geometrica del servidor."""

    numeric: NumericExportOperations
    processed: ProcessedExportOperations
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
        | InvalidResultError
        | ExportUnavailableError
        | ResourceLimitError
    ),
) -> PublicError:
    if isinstance(error, DataReadError):
        return error_lectura(error)
    if isinstance(error, InputMismatchError):
        return PublicError(
            422, "INPUT_MISMATCH", "input", "El archivo no coincide con el resultado."
        )
    if isinstance(error, InvalidResultError):
        return INVALID_RESULT
    if isinstance(error, ExportUnavailableError):
        return EXPORT_NOT_AVAILABLE
    return error_recursos(error)


def _ejecutar(
    solicitud: NumericExportData | SolicitudExportacionImagen,
    image: BinaryIO | None,
    limits: ResourceLimits,
    config: ConfiguracionExportacionHTTP,
) -> ExportResult:
    if isinstance(solicitud, NumericExportData):
        return exportar_resultado_numerico(solicitud, limits, config.numeric)
    if image is None:
        raise RuntimeError("falta archivo de solicitud ya validada")
    content = leer_archivo_acotado(image, limits)
    return exportar_resultado_imagen(content, solicitud, limits, config.processed)


def _procesar(
    image: BinaryIO | None,
    raw: str,
    limits: ResourceLimits,
    config: ConfiguracionExportacionHTTP,
) -> ExportResult:
    """Valida DTO y delega; errores de capa no se confunden con Pydantic."""
    content = raw.encode()
    validar_json_http(content, limits)
    try:
        dto = _EXPORT_REQUEST.validate_json(content, strict=True)
    except ValidationError as error:
        raise RequestContractError(error_validacion_resultados(error)) from None
    request_id = dto.snapshot.request_id
    if isinstance(dto, NumericExportRequest) != (image is None):
        raise RequestContractError(MALFORMED, request_id)
    try:
        solicitud = dto.a_solicitud(limits=limits, geometry_atol_mm=config.geometry_atol_mm)
    except ResourceLimitError as error:
        raise RequestContractError(error_recursos(error), request_id) from None
    except ExportUnavailableError:
        raise RequestContractError(EXPORT_NOT_AVAILABLE, request_id) from None
    except ValueError:
        raise RequestContractError(INVALID_RESULT, request_id) from None
    try:
        return _ejecutar(solicitud, image, limits, config)
    except (
        DataReadError,
        InputMismatchError,
        InvalidResultError,
        ExportUnavailableError,
        ResourceLimitError,
    ) as error:
        raise RequestContractError(_error_ejecucion(error), request_id) from None


def crear_router_exportacion(
    limits: ResourceLimits, config: ConfiguracionExportacionHTTP, capacity: ProcessingCapacity
) -> APIRouter:
    router = APIRouter(tags=["exportacion"])

    @router.post(
        "/exportar",
        response_class=Response,
        responses={
            200: {
                "description": "Archivo CSV o PNG de la ejecucion seleccionada",
                "content": {
                    media: {"schema": {"type": "string", "format": "binary"}}
                    for media in ("text/csv", "image/png")
                },
                "headers": {"Content-Disposition": {"schema": {"type": "string"}}},
            },
            **{status: {"model": ErrorDTO} for status in (400, 413, 415, 422, 503, 500)},
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "multipart/form-data": {
                        "schema": {
                            "type": "object",
                            "required": ["request"],
                            "additionalProperties": False,
                            "properties": {
                                "image": {
                                    "type": "string",
                                    "format": "binary",
                                    "description": "Obligatorio para PNG; no admitido para CSV",
                                },
                                "request": {
                                    "type": "string",
                                    "description": "JSON v2 numeric_csv o processed_png",
                                },
                            },
                        }
                    }
                },
            }
        },
    )
    async def exportar(request: Request) -> Response:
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
                if set(form) not in ({"request"}, {"request", "image"}):
                    raise RequestContractError(MALFORMED)
                raw, image = form["request"], form.get("image")
                if not isinstance(raw, str) or (
                    image is not None and not isinstance(image, UploadFile)
                ):
                    raise RequestContractError(MALFORMED)
                result = await run_in_threadpool(
                    _procesar,
                    image.file if isinstance(image, UploadFile) else None,
                    raw,
                    limits,
                    config,
                )
            finally:
                await form.close()
        return Response(
            content=result.content,
            media_type=result.media_type,
            headers={"Content-Disposition": f'attachment; filename="{result.filename}"'},
        )

    return router
