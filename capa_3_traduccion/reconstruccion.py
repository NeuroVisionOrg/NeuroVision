"""Reconstrucción de probabilidades y máscaras a partir de una solución convergente."""

import numpy as np
from numpy.typing import NDArray

from contratos.fallos_segmentacion import ReconstructionError
from contratos.imagen import ROISelection
from contratos.reconstruccion import ReconstructionContext
from contratos.resultados import SolverResult
from contratos.segmentacion import (
    SegmentationResult,
    VolumeSegmentationResult,
    validar_reconstruccion,
)
from contratos.volumen import ROI3DSelection

from .sistema_2d import crear_mascara_2d


def _contorno_interno(mascara: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Marca el lado de primer plano de cada transición horizontal o vertical en 2D."""
    contorno = np.zeros_like(mascara)

    izquierda = mascara[:, :-1]
    derecha = mascara[:, 1:]
    contorno[:, :-1] |= izquierda & ~derecha
    contorno[:, 1:] |= derecha & ~izquierda

    arriba = mascara[:-1, :]
    abajo = mascara[1:, :]
    contorno[:-1, :] |= arriba & ~abajo
    contorno[1:, :] |= abajo & ~arriba

    return contorno


def _toca_frontera(mascara: NDArray[np.bool_]) -> bool:
    """Indica si el primer plano llega al primer o último índice de algún eje."""
    return any(np.take(mascara, [0, -1], axis=eje).any() for eje in range(mascara.ndim))


def reconstruir(
    context: ReconstructionContext,
    result: SolverResult,
) -> SegmentationResult | VolumeSegmentationResult:
    """Devuelve cada valor a su píxel o vóxel y conserva las semillas exactas."""
    solucion = result.solution
    if not result.converged or solucion is None:
        raise ReconstructionError("Se requiere una solución convergente de SOR.")

    if solucion.shape != context.unknown_flat_indices.shape:
        raise ReconstructionError("Debe haber un valor por cada posición desconocida.")

    if solucion.dtype != np.float64 or not np.isfinite(solucion).all():
        raise ReconstructionError("La solución debe contener valores float64 finitos.")

    if np.any(solucion < 0) or np.any(solucion > 1):
        raise ReconstructionError("Las probabilidades deben estar entre 0 y 1.")

    # Con el mismo orden C del constructor, la fila de cada ecuación vuelve
    # a la posición que le corresponde dentro del recorte.
    probabilidades = np.empty(context.shape, dtype=np.float64, order="C")
    plano = probabilidades.ravel(order="C")
    plano[context.seed_flat_indices] = context.seed_values
    plano[context.unknown_flat_indices] = solucion

    umbral = context.model_config.threshold
    segmentacion: SegmentationResult | VolumeSegmentationResult

    if isinstance(context.roi, ROISelection):
        mascara = crear_mascara_2d(probabilidades, umbral)
        segmentacion = SegmentationResult(
            geometry=context.geometry,
            roi=context.roi,
            threshold=umbral,
            probability_map=probabilidades,
            mask=mascara,
            boundary_mask=_contorno_interno(mascara),
            solver_result=result,
            touches_boundary=_toca_frontera(mascara),
        )
    elif isinstance(context.roi, ROI3DSelection):
        # El umbral se aplica a todo el bloque [i, j, k].
        mascara = probabilidades >= umbral
        segmentacion = VolumeSegmentationResult(
            geometry=context.geometry,
            roi=context.roi,
            threshold=umbral,
            probability_map=probabilidades,
            mask=mascara,
            solver_result=result,
            touches_boundary=_toca_frontera(mascara),
        )
    else:
        raise ReconstructionError("Tipo de región incompatible con la reconstrucción.")

    validar_reconstruccion(context, segmentacion, probability_atol=0.0)
    return segmentacion
