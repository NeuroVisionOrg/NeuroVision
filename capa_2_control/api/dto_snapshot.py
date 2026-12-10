"""Snapshot v2 reenviado por el cliente: coherencia, no autenticidad."""

from dataclasses import dataclass
from math import isfinite
from typing import Self, cast

import numpy as np
from numpy.typing import NDArray
from pydantic import model_validator

from capa_2_control.api.dto_arreglos import ArrayDTO, decodificar_arreglo
from capa_2_control.api.dto_entrada import ROI2DDTO, Seed2DDTO, Seed3DDTO
from capa_2_control.api.dto_previsualizacion import ImageGeometry2D
from capa_2_control.api.dto_reconstruccion import ReconstructionDTO
from capa_2_control.api.dto_resultado import RunCoreDTO
from capa_2_control.casos_uso.ejecucion_segmentacion import ReconstructionStatus
from capa_2_control.casos_uso.revalidacion_resultados import IdentidadResultado
from capa_2_control.recursos import ResourceLimits
from contratos.geometria import InputGeometry, InputMode, SpatialGeometry
from contratos.imagen import ROISelection


class SnapshotReconstructionDTO(ReconstructionDTO):
    """Conserva el estado; CSV diagnostico puede omitir ambos arreglos."""

    @model_validator(mode="after")
    def validar_estado(self) -> Self:
        if self.status == ReconstructionStatus.OK and self.mask is None:
            if self.boundary_mask is not None or self.touches_boundary is None:
                raise ValueError("omision de arreglos incoherente con reconstruccion OK")
            return self
        return self._validar_estado_reconstruccion()


class RunSnapshotDTO(RunCoreDTO):
    """Subconjunto de RunResultDTO sin malla, grafica ni solucion."""

    reconstruction: SnapshotReconstructionDTO

    @model_validator(mode="after")
    def validar_snapshot(self) -> Self:
        shape = self._validar_seleccion()
        self._validar_configuracion()
        self._validar_reconstruccion(self.reconstruction, shape)
        return self


@dataclass(frozen=True, slots=True, eq=False)
class SnapshotValidado:
    """Datos coherentes estructuralmente; origen todavia no comprobado."""

    snapshot: RunSnapshotDTO
    geometry: InputGeometry
    mask: NDArray[np.bool_] | None
    boundary_mask: NDArray[np.bool_] | None

    @property
    def identidad(self) -> IdentidadResultado:
        """Proyecta la identidad al dominio, sin trasladar el DTO HTTP."""
        return IdentidadResultado(
            input_id=self.snapshot.input_id,
            preparation_version=self.snapshot.preparation_version,
            geometry=self.geometry,
        )

    def exigir_mascara(self) -> NDArray[np.bool_]:
        """Precondicion de evaluacion/PNG, no prueba de origen."""
        if self.mask is None:
            raise ValueError("se requiere una mascara valida en el snapshot")
        return self.mask


def _geometria(snapshot: RunSnapshotDTO, atol_mm: float) -> InputGeometry:
    geometry = snapshot.geometry
    if isinstance(geometry, ImageGeometry2D):
        return InputGeometry(
            InputMode.TWO_D, geometry.original_shape, geometry.work_shape, geometry.source_format
        )
    try:
        transform = np.asarray(geometry.t_work_to_original, dtype=np.int64)
    except OverflowError as exc:
        raise ValueError("transformacion fuera de rango int64") from exc
    spatial = SpatialGeometry(
        h_original=np.asarray(geometry.h_original, dtype=np.float64),
        h_work=np.asarray(geometry.h_work, dtype=np.float64),
        t_work_to_original=transform,
        spacing_mm=geometry.spacing_mm,
        axis_codes=geometry.axis_codes,
        affine_source=geometry.affine_source,
        atol_mm=atol_mm,
    )
    return InputGeometry(
        InputMode.THREE_D,
        geometry.original_shape,
        geometry.work_shape,
        geometry.source_format,
        spatial,
    )


def _binario(dto: ArrayDTO, limits: ResourceLimits) -> NDArray[np.bool_]:
    limits.validar_arreglo(dto.nbytes)
    decoded = decodificar_arreglo(dto, max_bytes=limits.max_array_bytes)
    if dto.dtype != "uint8" or decoded.dtype != np.dtype(np.uint8):
        raise ValueError("arreglo de mascara debe ser uint8")
    binary = cast(NDArray[np.uint8], decoded)
    if np.any(binary > 1):
        raise ValueError("arreglo de mascara debe contener solo 0 y 1")
    result = binary.astype(np.bool_)
    result.setflags(write=False)
    return result


def _validar_semillas(snapshot: RunSnapshotDTO, mask: NDArray[np.bool_]) -> None:
    roi = snapshot.roi
    for seed in snapshot.seeds:
        position: tuple[int, ...]
        if isinstance(roi, ROI2DDTO) and isinstance(seed, Seed2DDTO):
            position = (seed.y - roi.y_min, seed.x - roi.x_min)
        elif not isinstance(roi, ROI2DDTO) and isinstance(seed, Seed3DDTO):
            position = (seed.i - roi.i_min, seed.j - roi.j_min, seed.k - roi.k_min)
        else:
            raise ValueError("semilla incompatible con modo")
        if bool(mask[position]) != (seed.label == "foreground"):
            raise ValueError("la mascara no conserva las semillas")


def _mascaras(
    snapshot: RunSnapshotDTO, limits: ResourceLimits
) -> tuple[NDArray[np.bool_] | None, NDArray[np.bool_] | None]:
    reconstruction = snapshot.reconstruction
    if reconstruction.mask is None:
        return None, None
    # Comprobar ambos presupuestos antes de decodificar el primer arreglo.
    limits.validar_arreglo(reconstruction.mask.nbytes)
    if reconstruction.boundary_mask is not None:
        limits.validar_arreglo(reconstruction.boundary_mask.nbytes)
    mask = _binario(reconstruction.mask, limits)
    boundary = (
        _binario(reconstruction.boundary_mask, limits)
        if reconstruction.boundary_mask is not None
        else None
    )
    _validar_semillas(snapshot, mask)
    touches = any(np.any(np.take(mask, [0, -1], axis=axis)) for axis in range(mask.ndim))
    if touches != reconstruction.touches_boundary:
        raise ValueError("contacto de frontera incoherente")
    if boundary is not None and np.any(boundary & ~mask):
        raise ValueError("el contorno debe pertenecer al primer plano")
    return mask, boundary


def validar_snapshot(
    snapshot: RunSnapshotDTO, *, limits: ResourceLimits, geometry_atol_mm: float
) -> SnapshotValidado:
    """Valida un DTO parseado; el llamador ya debe haber acotado el JSON."""
    if isinstance(geometry_atol_mm, bool) or not isfinite(geometry_atol_mm) or geometry_atol_mm < 0:
        raise ValueError("tolerancia geometrica invalida")
    limits.validar_forma(snapshot.geometry.original_shape)
    limits.validar_forma(snapshot.geometry.work_shape)
    roi = snapshot.roi.a_dominio()
    elements = roi.area if isinstance(roi, ROISelection) else roi.volume
    limits.validar_roi(elements, len(snapshot.seeds))
    limits.validar_iteraciones(snapshot.effective_solver.max_iterations)
    geometry = _geometria(snapshot, geometry_atol_mm)
    mask, boundary = _mascaras(snapshot, limits)
    return SnapshotValidado(snapshot, geometry, mask, boundary)


def parsear_run_snapshot(
    content: bytes, *, limits: ResourceLimits, geometry_atol_mm: float
) -> SnapshotValidado:
    """Limita JSON antes del parseo; no reejecuta ni autentica la segmentacion."""
    limits.validar_json(len(content))
    snapshot = RunSnapshotDTO.model_validate_json(content, strict=True)
    return validar_snapshot(snapshot, limits=limits, geometry_atol_mm=geometry_atol_mm)
