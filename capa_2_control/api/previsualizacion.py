"""Ruta de previsualizacion disponible solo con operaciones reales configuradas."""

from typing import BinaryIO

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import Response

from capa_2_control.api.dto_previsualizacion import PreviewDTO
from capa_2_control.api.errores import (
    MALFORMED,
    RequestContractError,
    error_lectura,
    parsear_preview_http,
)
from capa_2_control.api.frontera_http import validar_multipart_completo
from capa_2_control.api.limites import serializar_preview_acotada
from capa_2_control.casos_uso.previsualizacion import PreviewOperations, preparar_previsualizacion
from capa_2_control.recursos import ProcessingCapacity, ResourceLimits, leer_archivo_acotado
from contratos.admision import DataReadError
from contratos.geometria import InputMode


def _procesar(
    stream: BinaryIO, request_json: str, limits: ResourceLimits, operations: PreviewOperations
) -> bytes:
    """Lectura, orquestacion y serializacion fuera del event loop."""
    dto = parsear_preview_http(request_json.encode("utf-8"), limits)
    content = leer_archivo_acotado(stream, limits)
    try:
        preview = preparar_previsualizacion(content, InputMode(dto.mode), limits, operations)
    except DataReadError as error:
        raise RequestContractError(error_lectura(error)) from None
    return serializar_preview_acotada(preview, limits)


def crear_router_preview(
    limits: ResourceLimits,
    operations: PreviewOperations,
    *,
    capacity: ProcessingCapacity | None = None,
) -> APIRouter:
    router = APIRouter(tags=["previsualizacion"])
    processing_capacity = capacity if capacity is not None else ProcessingCapacity(limits)

    @router.post(
        "/previsualizar",
        response_model=PreviewDTO,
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
                                    "description": "JSON PreviewRequest v2",
                                },
                            },
                        }
                    }
                },
            }
        },
    )
    async def previsualizar(request: Request) -> Response:
        media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if media_type != "multipart/form-data":
            raise RequestContractError(MALFORMED)
        with processing_capacity.ocupar():
            await validar_multipart_completo(request)
            async with request.form(
                max_files=1, max_fields=1, max_part_size=limits.max_request_bytes
            ) as form:
                if set(form) != {"image", "request"}:
                    raise RequestContractError(MALFORMED)
                image = form["image"]
                raw = form["request"]
                if not isinstance(image, UploadFile) or not isinstance(raw, str):
                    raise RequestContractError(MALFORMED)
                body = await run_in_threadpool(_procesar, image.file, raw, limits, operations)
        return Response(content=body, media_type="application/json")

    return router
