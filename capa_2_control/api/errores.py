"""Errores HTTP v2: solo codigos y mensajes publicos controlados."""

from dataclasses import dataclass
from http import HTTPStatus
from json import loads
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from capa_2_control.api.dto_entrada import (
    PreviewRequest,
    RequestDTO,
    SegmentRequest2D,
    SegmentRequest3D,
    parsear_segment_request,
)
from capa_2_control.api.limites import validar_presupuesto_segmentacion
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.admision import DataReadCode, DataReadError
from contratos.fallos_segmentacion import SelectionCode, SelectionError


class DiagnosticMessage(RequestDTO):
    stage: str
    code: str
    message: str
    request_id: UUID | None


class ErrorDTO(RequestDTO):
    contract_version: Literal["2"] = "2"
    error: DiagnosticMessage


@dataclass(frozen=True, slots=True)
class PublicError:
    status: int
    code: str
    stage: str
    message: str

    def response(self, request_id: UUID | None = None) -> JSONResponse:
        dto = ErrorDTO(
            error=DiagnosticMessage(
                stage=self.stage, code=self.code, message=self.message, request_id=request_id
            )
        )
        return JSONResponse(
            status_code=self.status,
            content=dto.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )


MALFORMED = PublicError(400, "MALFORMED_REQUEST", "request", "Solicitud no valida.")
UNSUPPORTED_VERSION = PublicError(
    400, "UNSUPPORTED_CONTRACT_VERSION", "request", "Version de contrato no soportada."
)
INTERNAL = PublicError(500, "INTERNAL_ERROR", "control", "Error interno de procesamiento.")
INVALID_REFERENCE = PublicError(
    422, "INVALID_REFERENCE", "reference", "Referencia o asociacion no valida."
)
INVALID_RESULT = PublicError(
    422, "INVALID_RESULT", "result", "Resultado reenviado no valido para la operacion."
)
EXPORT_NOT_AVAILABLE = PublicError(
    422, "EXPORT_NOT_AVAILABLE", "export", "Exportacion no disponible para esta ejecucion."
)

_RESOURCES = {
    ResourceCode.FILE_TOO_LARGE: PublicError(
        413, "FILE_TOO_LARGE", "request", "El archivo supera el limite permitido."
    ),
    ResourceCode.DECOMPRESSED_LIMIT: PublicError(
        413, "DECOMPRESSED_LIMIT", "input", "Los datos exceden el limite de admision."
    ),
    ResourceCode.ROI_LIMIT: PublicError(
        413, "ROI_LIMIT", "selection", "La seleccion supera el limite permitido."
    ),
    ResourceCode.PAYLOAD_LIMIT: PublicError(
        413, "PAYLOAD_LIMIT", "request", "Se excedio el presupuesto de bytes."
    ),
    ResourceCode.INVALID_SOLVER_CONFIG: PublicError(
        422, "INVALID_SOLVER_CONFIG", "solver", "Configuracion SOR fuera de la politica."
    ),
    ResourceCode.RESOURCE_BUSY: PublicError(
        503, "RESOURCE_BUSY", "control", "Capacidad ocupada. Intente nuevamente."
    ),
}

_READ_ERRORS = {
    DataReadCode.UNSUPPORTED_FORMAT: PublicError(
        415, "UNSUPPORTED_FORMAT", "input", "Formato no soportado."
    ),
    DataReadCode.INVALID_IMAGE: PublicError(
        422, "INVALID_IMAGE", "input", "Archivo de imagen no valido."
    ),
    DataReadCode.UNSUPPORTED_COLOR: PublicError(
        422, "UNSUPPORTED_COLOR", "input", "Se requiere intensidad escalar."
    ),
    DataReadCode.UNSUPPORTED_GEOMETRY: PublicError(
        422, "UNSUPPORTED_GEOMETRY", "input", "Geometria no admitida."
    ),
    DataReadCode.DECOMPRESSED_LIMIT: PublicError(
        413, "DECOMPRESSED_LIMIT", "input", "Los datos exceden el limite de admision."
    ),
}

_SELECTION_ERRORS: dict[str, PublicError] = {
    SelectionCode.INVALID_ROI: PublicError(422, "INVALID_ROI", "selection", "ROI no valida."),
    SelectionCode.SEED_OUT_OF_BOUNDS: PublicError(
        422, "SEED_OUT_OF_BOUNDS", "selection", "Semilla fuera de la ROI."
    ),
    SelectionCode.MISSING_SEED_CLASS: PublicError(
        422, "MISSING_SEED_CLASS", "selection", "Marque semillas de primer plano y fondo."
    ),
    SelectionCode.DUPLICATE_SEEDS: PublicError(
        422, "DUPLICATE_SEEDS", "selection", "No se admiten posiciones duplicadas."
    ),
    SelectionCode.NO_UNKNOWNS: PublicError(
        422, "NO_UNKNOWNS", "selection", "No quedan incognitas."
    ),
}

_FIELDS = {
    "model": PublicError(422, "INVALID_MODEL_CONFIG", "model", "Parametros de modelo invalidos."),
    "solver": PublicError(422, "INVALID_SOLVER_CONFIG", "solver", "Parametros SOR invalidos."),
    "roi": PublicError(422, "INVALID_ROI", "selection", "Region de interes no valida."),
}

_HTTP_ERRORS = {
    400: MALFORMED,
    413: _RESOURCES[ResourceCode.PAYLOAD_LIMIT],
    415: PublicError(415, "UNSUPPORTED_FORMAT", "input", "Formato no soportado."),
    503: _RESOURCES[ResourceCode.RESOURCE_BUSY],
    500: INTERNAL,
}


class RequestContractError(ValueError):
    """Error detectado exclusivamente al validar una solicitud del cliente."""

    def __init__(self, public: PublicError, request_id: UUID | None = None) -> None:
        super().__init__(public.message)
        self.public = public
        self.request_id = request_id


def error_lectura(error: DataReadError) -> PublicError:
    return _READ_ERRORS[error.code]


def error_seleccion(error: SelectionError) -> PublicError:
    return _SELECTION_ERRORS[error.code]


def error_recursos(error: ResourceLimitError) -> PublicError:
    return _RESOURCES[error.code]


def error_validacion(error: ValidationError) -> PublicError:
    """Usa metadatos, nunca valores, mensajes originales ni contexto del cliente."""
    details = error.errors(include_input=False, include_context=False, include_url=False)
    if any(
        d["loc"][-1:] == ("contract_version",) and d["type"] == "literal_error" for d in details
    ):
        return UNSUPPORTED_VERSION
    if any(d["type"] in {"extra_forbidden", "json_invalid", "union_tag_invalid"} for d in details):
        return MALFORMED
    for detail in details:
        selection = _SELECTION_ERRORS.get(detail["type"])
        if selection is not None:
            return selection
        location = detail["loc"]
        if location and location[0] in ("2d", "3d"):
            location = location[1:]
        field = location[0] if location else None
        if isinstance(field, str) and field in _FIELDS:
            return _FIELDS[field]
        if field == "seeds" and detail["type"] == "greater_than_equal":
            return _SELECTION_ERRORS[SelectionCode.SEED_OUT_OF_BOUNDS]
    return MALFORMED


def error_validacion_resultados(error: ValidationError) -> PublicError:
    """Conserva errores de esquema y version; distingue incoherencias del snapshot."""
    public = error_validacion(error)
    if public != MALFORMED:
        return public
    details = error.errors(include_input=False, include_context=False, include_url=False)
    if details and all(
        detail["type"] == "value_error"
        and (
            detail["loc"][:1] == ("snapshot",)
            or detail["loc"][:2] in (("numeric_csv", "snapshot"), ("processed_png", "snapshot"))
        )
        for detail in details
    ):
        return INVALID_RESULT
    return MALFORMED


def _rechazar_claves_duplicadas(
    pairs: list[tuple[str, object]],
) -> None:
    seen: set[str] = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError("Clave JSON duplicada")
        seen.add(key)


def validar_json_http(content: bytes, limits: ResourceLimits) -> None:
    """Acota y rechaza JSON ambiguo antes de validar el DTO."""
    limits.validar_json(len(content))
    try:
        # No convertir valores numericos ni reutilizar el resultado.
        # Pydantic conserva la validacion semantica y de tipos.
        loads(
            content,
            object_pairs_hook=_rechazar_claves_duplicadas,
            parse_int=str,
            parse_float=str,
            parse_constant=str,
        )
    except (ValueError, RecursionError):
        raise RequestContractError(MALFORMED) from None


def parsear_preview_http(content: bytes, limits: ResourceLimits) -> PreviewRequest:
    validar_json_http(content, limits)
    try:
        return PreviewRequest.model_validate_json(content, strict=True)
    except ValidationError as error:
        raise RequestContractError(error_validacion(error)) from None


def parsear_segmentacion_http(
    content: bytes, limits: ResourceLimits
) -> SegmentRequest2D | SegmentRequest3D:
    validar_json_http(content, limits)
    try:
        dto = parsear_segment_request(content)
    except ValidationError as error:
        raise RequestContractError(error_validacion(error)) from None
    try:
        validar_presupuesto_segmentacion(dto, limits)
    except ResourceLimitError as error:
        raise RequestContractError(error_recursos(error), dto.request_id) from None
    return dto


async def _error_http(_request: Request, error: Exception) -> JSONResponse:
    """No serializa detail, body, errores originales ni encabezados arbitrarios."""
    if isinstance(error, RequestValidationError):
        return MALFORMED.response()
    if isinstance(error, HTTPException):
        public = _HTTP_ERRORS.get(error.status_code)
        if public is not None:
            return public.response()
        response = PublicError(
            error.status_code, "HTTP_ERROR", "request", "Operacion HTTP no disponible."
        ).response()
        if (
            error.status_code == HTTPStatus.METHOD_NOT_ALLOWED
            and error.headers
            and "Allow" in error.headers
        ):
            response.headers["Allow"] = error.headers["Allow"]
        return response
    return INTERNAL.response()


def registrar_errores(app: FastAPI) -> None:
    """Los errores Pydantic internos no se confunden con entradas invalidas."""
    app.add_exception_handler(RequestValidationError, _error_http)
    app.add_exception_handler(HTTPException, _error_http)
