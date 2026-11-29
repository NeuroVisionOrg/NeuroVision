"""Transporte de la reconstruccion validada; no segmenta ni calcula contornos."""

from dataclasses import replace
from typing import Self

import numpy as np
from pydantic import model_validator

from capa_2_control.api.dto_arreglos import ArrayDTO, codificar_arreglo
from capa_2_control.api.dto_entrada import RequestDTO
from capa_2_control.casos_uso.ejecucion_segmentacion import (
    ReconstructionStatus,
    ResultadoEjecucion,
)
from capa_2_control.recursos import ResourceLimits
from contratos.segmentacion import SegmentationResult, VolumeSegmentationResult

_RANK_2D = 2


class ReconstructionDTO(RequestDTO):
    """Metadatos y arreglos locales de ROI; no valida snapshots de clientes."""

    status: ReconstructionStatus
    mask: ArrayDTO | None
    boundary_mask: ArrayDTO | None
    touches_boundary: bool | None
    warnings: tuple[str, ...]

    @model_validator(mode="after")
    def validar_estado(self) -> Self:
        return self._validar_estado_reconstruccion()

    def _validar_estado_reconstruccion(self) -> Self:
        if self.status != ReconstructionStatus.OK:
            if any(
                value is not None
                for value in (self.mask, self.boundary_mask, self.touches_boundary)
            ):
                raise ValueError("reconstruccion no valida no admite arreglos ni contacto")
            return self
        if self.mask is None or self.touches_boundary is None:
            raise ValueError("reconstruccion OK requiere mascara y contacto")
        if self.mask.dtype != "uint8" or len(self.mask.shape) not in (2, 3):
            raise ValueError("mascara debe ser uint8 espacial 2D o 3D")
        self._validar_contorno(self.mask)
        return self

    def _validar_contorno(self, mask: ArrayDTO) -> None:
        if len(mask.shape) == _RANK_2D:
            if self.boundary_mask is None:
                raise ValueError("reconstruccion 2D requiere contorno")
            if self.boundary_mask.dtype != "uint8" or self.boundary_mask.shape != mask.shape:
                raise ValueError("contorno incompatible con mascara")
        elif self.boundary_mask is not None:
            raise ValueError("reconstruccion 3D no publica contorno 2D")


def _validar_correspondencia(
    result: ResultadoEjecucion, reconstruction: SegmentationResult | VolumeSegmentationResult
) -> None:
    if (
        result.reconstruction_status != ReconstructionStatus.OK
        or reconstruction.solver_result is not result.solver
        or reconstruction.geometry is not result.geometry
        or reconstruction.geometry.mode != result.solicitud.mode
        or reconstruction.geometry.work_shape != result.solicitud.work_shape
        or reconstruction.roi != result.solicitud.selection[0]
        or reconstruction.threshold != result.solicitud.model.threshold
    ):
        raise ValueError("reconstruccion incompatible con la ejecucion")


def _validar_presupuesto(
    reconstruction: SegmentationResult | VolumeSegmentationResult, limits: ResourceLimits
) -> None:
    # uint8 ocupa un byte por elemento. Verificar antes de convertir o codificar.
    size = reconstruction.mask.size
    limits.validar_arreglo(size)
    encoded = 4 * ((size + 2) // 3)
    if isinstance(reconstruction, SegmentationResult):
        boundary_size = reconstruction.boundary_mask.size
        limits.validar_arreglo(boundary_size)
        encoded += 4 * ((boundary_size + 2) // 3)
    # Cota inferior, no sustituye el presupuesto del JSON completo de PL-03.4d.
    limits.validar_respuesta(encoded)


def a_dto_reconstruccion(
    result: ResultadoEjecucion, *, limits: ResourceLimits
) -> ReconstructionDTO:
    """Copia mascaras booleanas a uint8 0/1, sin ampliar la ROI ni exponer p."""
    reconstruction = result.reconstruction
    if reconstruction is None:
        return ReconstructionDTO(
            status=result.reconstruction_status,
            mask=None,
            boundary_mask=None,
            touches_boundary=None,
            warnings=(),
        )
    _validar_correspondencia(result, reconstruction)
    _validar_presupuesto(reconstruction, limits)
    # Revalidar el contrato ya existente: frozen no congela los ndarray.
    # No reconstruye probabilidades ni verifica de nuevo la solucion contra A,b.
    reconstruction = replace(reconstruction)
    boundary = None
    if isinstance(reconstruction, SegmentationResult):
        boundary = codificar_arreglo(
            reconstruction.boundary_mask.astype(np.uint8), max_bytes=limits.max_array_bytes
        )
    return ReconstructionDTO(
        status=ReconstructionStatus.OK,
        mask=codificar_arreglo(
            reconstruction.mask.astype(np.uint8), max_bytes=limits.max_array_bytes
        ),
        boundary_mask=boundary,
        touches_boundary=reconstruction.touches_boundary,
        warnings=reconstruction.warnings,
    )
