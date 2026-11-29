"""Prepara una ejecucion de segmentacion sin construir el grafo ni resolver SOR."""

from dataclasses import dataclass
from enum import StrEnum
from math import prod
from uuid import UUID

import numpy as np

from capa_2_control.casos_uso.operaciones_segmentacion import TranslationOperations
from capa_2_control.casos_uso.previsualizacion import (
    InputMismatchError,
    leer_datos_verificados,
    previsualizar_datos_verificados,
)
from capa_2_control.recursos import ResourceLimits
from capa_2_control.validaciones import validar_seleccion, validar_seleccion_3d_forma
from contratos.geometria import InputGeometry, InputMode, validar_forma
from contratos.imagen import ROISelection, SeedLabel, SeedSelection
from contratos.reconstruccion import (
    ModelConfig,
    PreparedROI,
    SystemBuildResult,
    calcular_digest_sistema,
    forma_roi,
)
from contratos.seleccion import Selection
from contratos.solver import InvalidSolverConfigError, SolverConfig
from contratos.volumen import ROI3DSelection, Seed3DSelection


class SelectionCode(StrEnum):
    INVALID_ROI = "INVALID_ROI"
    SEED_OUT_OF_BOUNDS = "SEED_OUT_OF_BOUNDS"
    NO_UNKNOWNS = "NO_UNKNOWNS"


class SelectionError(ValueError):
    """Rechazo de una seleccion antes de construir el sistema."""

    def __init__(self, code: SelectionCode) -> None:
        super().__init__(code.value)
        self.code = code


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class SolicitudSegmentacion:
    """Entrada de dominio de Control; no depende de Pydantic ni HTTP."""

    request_id: UUID
    input_id: str
    preparation_version: str
    mode: InputMode
    work_shape: tuple[int, ...]
    selection: Selection
    model: ModelConfig
    solver: SolverConfig


@dataclass(frozen=True, slots=True, eq=False)
class EjecucionPreparada:
    """Sistema aceptado y metadatos necesarios para continuar con Metodos."""

    solicitud: SolicitudSegmentacion
    build: SystemBuildResult
    preview_warnings: tuple[str, ...]


def _validar_seleccion_2d(shape: tuple[int, ...], roi: ROISelection, seeds: SeedSelection) -> None:
    validar_forma(shape, 2)
    height, width = shape
    if roi.x_max > width or roi.y_max > height:
        raise SelectionError(SelectionCode.INVALID_ROI)
    if len(seeds.seeds) >= roi.area:
        raise SelectionError(SelectionCode.NO_UNKNOWNS)
    try:
        validar_seleccion(width, height, roi, seeds)
    except ValueError:
        raise SelectionError(SelectionCode.SEED_OUT_OF_BOUNDS) from None


def _validar_seleccion_3d(
    shape: tuple[int, ...], roi: ROI3DSelection, seeds: Seed3DSelection
) -> None:
    validar_forma(shape, 3)
    if any(hi > size for hi, size in zip(roi.maximum, shape, strict=True)):
        raise SelectionError(SelectionCode.INVALID_ROI)
    if len(seeds.seeds) >= roi.volume:
        raise SelectionError(SelectionCode.NO_UNKNOWNS)
    try:
        validar_seleccion_3d_forma(shape, roi, seeds)
    except ValueError:
        raise SelectionError(SelectionCode.SEED_OUT_OF_BOUNDS) from None


def _validar_seleccion_declarada(solicitud: SolicitudSegmentacion) -> None:
    """Reutiliza las reglas de composicion antes de invocar Traduccion."""
    roi, seeds = solicitud.selection
    if (
        solicitud.mode == InputMode.TWO_D
        and isinstance(roi, ROISelection)
        and isinstance(seeds, SeedSelection)
    ):
        _validar_seleccion_2d(solicitud.work_shape, roi, seeds)
    elif (
        solicitud.mode == InputMode.THREE_D
        and isinstance(roi, ROI3DSelection)
        and isinstance(seeds, Seed3DSelection)
    ):
        _validar_seleccion_3d(solicitud.work_shape, roi, seeds)
    else:
        raise SelectionError(SelectionCode.INVALID_ROI)


def _validar_presupuesto(solicitud: SolicitudSegmentacion, limits: ResourceLimits) -> None:
    _validar_seleccion_declarada(solicitud)
    limits.validar_forma(solicitud.work_shape)
    roi, seeds = solicitud.selection
    elements = roi.area if isinstance(roi, ROISelection) else roi.volume
    limits.validar_roi(elements, len(seeds.seeds))
    if solicitud.solver.x0 is not None:
        raise InvalidSolverConfigError("La segmentacion asistida requiere inicializacion cero.")
    limits.validar_iteraciones(solicitud.solver.max_iterations)


def _semillas_correspondientes(prepared: PreparedROI, selection: Selection) -> bool:
    """Comprueba la correspondencia inversa, sin preparar ni modificar semillas."""
    roi, seeds = selection
    expected: set[tuple[tuple[int, ...], int]]
    origin: tuple[int, ...]
    if isinstance(roi, ROISelection) and isinstance(seeds, SeedSelection):
        expected = {
            ((seed.y, seed.x), int(seed.label == SeedLabel.FOREGROUND)) for seed in seeds.seeds
        }
        origin = (roi.y_min, roi.x_min)
    elif isinstance(roi, ROI3DSelection) and isinstance(seeds, Seed3DSelection):
        expected = {
            (seed.position, int(seed.label == SeedLabel.FOREGROUND)) for seed in seeds.seeds
        }
        origin = roi.origin
    else:
        return False
    shape = forma_roi(prepared.geometry, prepared.roi)
    actual = {
        (
            tuple(
                int(position) + start
                for position, start in zip(
                    np.unravel_index(int(index), shape, order="C"), origin, strict=True
                )
            ),
            int(value),
        )
        for index, value in zip(prepared.seed_flat_indices, prepared.seed_values, strict=True)
    }
    return expected == actual


def _validar_preparacion(
    prepared: PreparedROI, geometry: InputGeometry, solicitud: SolicitudSegmentacion
) -> None:
    roi, _seeds = solicitud.selection
    if prepared.geometry is not geometry or prepared.roi != roi:
        raise RuntimeError("Traduccion preparo una ROI de otro dominio")
    if not _semillas_correspondientes(prepared, solicitud.selection):
        raise RuntimeError("Traduccion preparo semillas distintas de la seleccion")
    if prepared.normalized.normalization != prepared.normalization_record.policy:
        raise RuntimeError("Traduccion devolvio una politica de normalizacion incompatible")


def _validar_construccion(
    build: SystemBuildResult, prepared: PreparedROI, model: ModelConfig
) -> None:
    context = build.context
    if (
        context.geometry is not prepared.geometry
        or context.roi != prepared.roi
        or context.normalization_record != prepared.normalization_record
        or context.model_config != model
    ):
        raise RuntimeError("El contexto del sistema no corresponde a la preparacion")
    if not np.array_equal(
        context.seed_flat_indices, prepared.seed_flat_indices
    ) or not np.array_equal(context.seed_values, prepared.seed_values):
        raise RuntimeError("La construccion cambio las semillas preparadas")
    expected_n = prod(context.shape) - int(prepared.seed_flat_indices.size)
    if build.system.n != expected_n or calcular_digest_sistema(build.system) != build.system_digest:
        raise RuntimeError("El sistema no corresponde a las incognitas o al digest declarado")


def preparar_ejecucion(
    content: bytes,
    solicitud: SolicitudSegmentacion,
    limits: ResourceLimits,
    translation: TranslationOperations,
) -> EjecucionPreparada:
    """Coteja la entrada y solicita exclusivamente las operaciones de Traduccion."""
    limits.validar_archivo(len(content))
    _validar_presupuesto(solicitud, limits)
    data = leer_datos_verificados(
        content, solicitud.mode, limits, translation, expected_input_id=solicitud.input_id
    )
    if data.geometry.work_shape != solicitud.work_shape:
        raise InputMismatchError("La forma real no coincide con la entrada previsualizada.")
    preview = previsualizar_datos_verificados(data, translation)
    if preview.preparation_version != solicitud.preparation_version:
        raise InputMismatchError("La version de preparacion cambio; vuelva a previsualizar.")
    warnings = preview.warnings
    del preview
    prepared = translation.preparar_roi(data, solicitud.selection)
    _validar_preparacion(prepared, data.geometry, solicitud)
    build = translation.construir_sistema(prepared, solicitud.model)
    _validar_construccion(build, prepared, solicitud.model)
    return EjecucionPreparada(solicitud, build, warnings)
