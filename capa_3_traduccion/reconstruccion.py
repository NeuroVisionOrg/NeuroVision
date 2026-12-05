"""Reconstrucción de probabilidades, máscara y contorno de una ROI 2D."""

import numpy as np
from numpy.typing import NDArray

from capa_3_traduccion.sistema_2d import crear_mascara_2d
from contratos.fallos_segmentacion import ReconstructionError
from contratos.imagen import ROISelection
from contratos.reconstruccion import ReconstructionContext
from contratos.resultados import SolverResult
from contratos.segmentacion import SegmentationResult, validar_reconstruccion


def _contorno_interno(mascara: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Marca píxeles de primer plano con un vecino de fondo dentro de la ROI."""
    contorno = np.zeros_like(mascara)

    # Compara cada píxel con el de su derecha y marca el lado de primer plano.
    izquierda = mascara[:, :-1]
    derecha = mascara[:, 1:]
    contorno[:, :-1] |= izquierda & ~derecha
    contorno[:, 1:] |= derecha & ~izquierda

    # Repite la comparación para vecinos verticales.
    arriba = mascara[:-1, :]
    abajo = mascara[1:, :]
    contorno[:-1, :] |= arriba & ~abajo
    contorno[1:, :] |= abajo & ~arriba

    return contorno


def reconstruir(
    context: ReconstructionContext,
    result: SolverResult,
) -> SegmentationResult:
    """Devuelve cada valor de SOR a su píxel y conserva las semillas exactas."""
    if not isinstance(context.roi, ROISelection):
        raise ReconstructionError("Esta reconstrucción requiere una ROI 2D.")

    solucion = result.solution
    if not result.converged or solucion is None:
        raise ReconstructionError("Se requiere una solución convergente de SOR.")

    if solucion.shape != context.unknown_flat_indices.shape:
        raise ReconstructionError("Debe haber un valor por cada píxel desconocido.")

    if solucion.dtype != np.float64 or not np.isfinite(solucion).all():
        raise ReconstructionError("La solución debe contener valores float64 finitos.")

    if np.any(solucion < 0) or np.any(solucion > 1):
        raise ReconstructionError("Las probabilidades deben estar entre 0 y 1.")

    # El contexto ya validó que semillas e incógnitas cubren toda la ROI.
    probabilidades = np.empty(context.shape, dtype=np.float64, order="C")
    plano = probabilidades.ravel(order="C")
    plano[context.seed_flat_indices] = context.seed_values
    plano[context.unknown_flat_indices] = solucion

    umbral = context.model_config.threshold
    mascara = crear_mascara_2d(probabilidades, umbral)
    toca_frontera = bool(
        mascara[0, :].any() or mascara[-1, :].any() or mascara[:, 0].any() or mascara[:, -1].any()
    )

    segmentacion = SegmentationResult(
        geometry=context.geometry,
        roi=context.roi,
        threshold=umbral,
        probability_map=probabilidades,
        mask=mascara,
        boundary_mask=_contorno_interno(mascara),
        solver_result=result,
        touches_boundary=toca_frontera,
    )

    # La reconstrucción copia cada valor de la solución sin redondearlo.
    validar_reconstruccion(context, segmentacion, probability_atol=0.0)
    return segmentacion
