"""Coincidencia entre la segmentación y la referencia alineada dentro de la ROI."""

import numpy as np
from numpy.typing import NDArray

from contratos.datos import AlignedReference
from contratos.fallos_segmentacion import InvalidReferenceError, InvalidResultError
from contratos.servicios import MetricsResult


def calcular_metricas(mask: NDArray[np.bool_], reference: AlignedReference) -> MetricsResult:
    """Cuenta posiciones comunes, sobrantes y faltantes en dos o tres dimensiones."""
    if mask.dtype != np.dtype("bool"):
        raise InvalidResultError("La máscara de segmentación debe ser booleana.")
    if mask.shape != reference.mask.shape:
        raise InvalidReferenceError("Las máscaras deben tener la misma forma en la ROI.")

    marcados = int(np.count_nonzero(mask))
    esperados = int(np.count_nonzero(reference.mask))
    aciertos = int(np.count_nonzero(mask & reference.mask))
    union = marcados + esperados - aciertos

    return MetricsResult(
        mode=reference.geometry.mode,
        reference_id=reference.reference_id,
        reference_policy=reference.reference_policy,
        foreground_count=marcados,
        reference_count=esperados,
        true_positives=aciertos,
        false_positives=marcados - aciertos,
        false_negatives=esperados - aciertos,
        dice=2 * aciertos / (marcados + esperados) if union else None,
        iou=aciertos / union if union else None,
    )
