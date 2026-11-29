"""Coordina exportacion CSV y PNG, sin ejecutar SOR ni generar archivos."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from capa_2_control.casos_uso.previsualizacion import PreviewOperations
from capa_2_control.casos_uso.revalidacion_resultados import IdentidadResultado, revalidar_origen
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.exportacion import NumericExportData, ProcessedImageExportData
from contratos.fallos_segmentacion import (
    ExportLimitError,
    ExportUnavailableError,
    InvalidResultError,
)
from contratos.imagen import ROISelection
from contratos.reconstruccion import ROI, forma_roi
from contratos.servicios import ExportResult
from contratos.volumen import ROI3DSelection


class NumericExportOperations(Protocol):
    """Servicios genera el archivo; recibe datos compartidos, no DTO HTTP."""

    def exportar_numerico(self, data: NumericExportData, *, max_bytes: int) -> ExportResult: ...


def exportar_resultado_numerico(
    data: NumericExportData, limits: ResourceLimits, operations: NumericExportOperations
) -> ExportResult:
    """Devuelve el archivo exacto de Servicios, acotado y sin reserializarlo."""
    limits.validar_iteraciones(data.diagnostic.max_iterations)
    try:
        result = operations.exportar_numerico(data, max_bytes=limits.max_response_bytes)
    except ExportLimitError as exc:
        raise ResourceLimitError(
            ResourceCode.PAYLOAD_LIMIT, "la exportacion supera el limite de bytes"
        ) from exc
    return _validar_csv(result, limits)


def _validar_csv(result: object, limits: ResourceLimits) -> ExportResult:
    if not isinstance(result, ExportResult):
        raise RuntimeError("Servicios devolvio un contrato de exportacion invalido")
    if result.media_type != "text/csv" or not result.filename.endswith(".csv"):
        raise RuntimeError("Servicios devolvio un formato de exportacion incompatible")
    limits.validar_respuesta(len(result.content))
    try:
        result.content.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise RuntimeError("Servicios devolvio un CSV no UTF-8") from exc
    return result


@dataclass(frozen=True, slots=True, eq=False, kw_only=True)
class SolicitudExportacionImagen:
    """Proyeccion de un snapshot convergente con mascara validada."""

    run_id: UUID
    identity: IdentidadResultado
    roi: ROI
    mask: NDArray[np.bool_]
    boundary_mask: NDArray[np.bool_] | None
    slice_index: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, UUID):
            raise InvalidResultError("identificador de ejecucion invalido")
        try:
            shape = forma_roi(self.identity.geometry, self.roi)
        except ValueError as exc:
            raise InvalidResultError("ROI de resultado invalida") from exc
        if self.mask.shape != shape or self.mask.dtype != np.dtype("bool"):
            raise InvalidResultError("mascara incompatible con ROI")
        self._validar_corte()

    def _validar_corte(self) -> None:
        boundary = self.boundary_mask
        if isinstance(self.roi, ROISelection):
            if self.slice_index is not None:
                raise ExportUnavailableError("PNG 2D no admite indice axial")
            if (
                boundary is None
                or boundary.shape != self.mask.shape
                or boundary.dtype != np.dtype("bool")
            ):
                raise InvalidResultError("PNG 2D requiere contorno compatible")
        else:
            if boundary is not None:
                raise InvalidResultError("PNG 3D no admite contorno reenviado")
            k = self.slice_index
            if k is None or type(k) is not int:
                raise ExportUnavailableError("PNG 3D requiere indice axial entero")
            if not self.roi.k_min <= k < self.roi.k_max:
                raise ExportUnavailableError("corte fuera de la ROI evaluada")


class ImageExportOperations(Protocol):
    """Servicios genera el PNG de la vista; Control no dibuja ni codifica."""

    def exportar_imagen(
        self, data: ProcessedImageExportData, *, max_bytes: int
    ) -> ExportResult: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcessedExportOperations:
    translation: PreviewOperations
    services: ImageExportOperations


def _proyectar_plano(
    request: SolicitudExportacionImagen, view: NDArray[np.uint8]
) -> ProcessedImageExportData:
    roi = request.roi
    boundary = request.boundary_mask
    mask = request.mask
    if isinstance(roi, ROI3DSelection):
        k = request.slice_index
        if k is None:
            raise RuntimeError("falta indice axial de solicitud validada")
        # C-02: volumen [i,j,k], plano [j,i]. El indice local solo se usa en ROI.
        view = view[:, :, k].T
        mask = mask[:, :, k - roi.k_min].T
        xy = (roi.i_min, roi.j_min)
    else:
        xy = (roi.x_min, roi.y_min)
    view = view.view()
    mask = mask.view()
    view.setflags(write=False)
    mask.setflags(write=False)
    if boundary is not None:
        boundary = boundary.view()
        boundary.setflags(write=False)
    return ProcessedImageExportData(
        run_id=request.run_id,
        mode=request.identity.geometry.mode,
        preparation_version=request.identity.preparation_version,
        slice_index=request.slice_index,
        view=view,
        mask=mask,
        boundary_mask=boundary,
        origin_xy=xy,
    )


# Comprobaciones de transporte, no un decodificador PNG ni un validador de imagen.
_PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
_PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"
_PNG_MIN_BYTES = 45


def _validar_png(
    result: object, data: ProcessedImageExportData, limits: ResourceLimits
) -> ExportResult:
    if not isinstance(result, ExportResult):
        raise RuntimeError("Servicios devolvio un contrato de exportacion invalido")
    if result.media_type != "image/png" or result.filename != data.filename:
        raise RuntimeError("Servicios devolvio un formato o identidad de PNG incompatible")
    limits.validar_respuesta(len(result.content))
    content = result.content
    if (
        len(content) < _PNG_MIN_BYTES
        or not content.startswith(_PNG_HEADER)
        or not content.endswith(_PNG_END)
    ):
        raise RuntimeError("Servicios devolvio una cabecera o terminacion PNG invalida")
    width = int.from_bytes(content[16:20], "big")
    height = int.from_bytes(content[20:24], "big")
    if (height, width) != data.view.shape:
        raise RuntimeError("dimensiones PNG incompatibles con el plano solicitado")
    return result


def exportar_resultado_imagen(
    image_content: bytes,
    request: SolicitudExportacionImagen,
    limits: ResourceLimits,
    operations: ProcessedExportOperations,
) -> ExportResult:
    """Revalida origen, selecciona el plano y delega la generacion a Servicios."""
    limits.validar_archivo(len(image_content))
    limits.validar_arreglo(request.mask.nbytes)
    if request.boundary_mask is not None:
        limits.validar_arreglo(request.boundary_mask.nbytes)
    origin = revalidar_origen(image_content, request.identity, limits, operations.translation)
    limits.validar_descompresion(origin.preview.uint8_view.nbytes)
    data = _proyectar_plano(request, origin.preview.uint8_view)
    try:
        result = operations.services.exportar_imagen(data, max_bytes=limits.max_response_bytes)
    except ExportLimitError as exc:
        raise ResourceLimitError(
            ResourceCode.PAYLOAD_LIMIT, "la exportacion supera el limite de bytes"
        ) from exc
    return _validar_png(result, data, limits)
