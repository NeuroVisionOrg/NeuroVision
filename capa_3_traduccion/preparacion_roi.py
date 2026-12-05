"""Preparación de una región 2D y sus semillas para construir el sistema."""

import numpy as np
from numpy.typing import NDArray

from contratos.datos import DecodedData
from contratos.fallos_segmentacion import SelectionCode, SelectionError
from contratos.imagen import ImageData, ROISelection, SeedLabel, SeedSelection
from contratos.reconstruccion import NormalizationRecord, PreparedROI, forma_roi
from contratos.seleccion import Selection


def _semillas_locales(
    roi: ROISelection,
    seleccion: SeedSelection,
) -> tuple[NDArray[np.int64], NDArray[np.uint8]]:
    """Convierte coordenadas de la imagen en índices dentro del recorte."""
    pares: list[tuple[int, int]] = []

    for semilla in seleccion.seeds:
        if not (roi.x_min <= semilla.x < roi.x_max and roi.y_min <= semilla.y < roi.y_max):
            raise SelectionError(SelectionCode.SEED_OUT_OF_BOUNDS)

        fila = semilla.y - roi.y_min
        columna = semilla.x - roi.x_min
        indice = fila * roi.width + columna
        valor = int(semilla.label == SeedLabel.FOREGROUND)
        pares.append((indice, valor))

    # SeedSelection ya exige posiciones únicas y al menos una semilla de cada clase.
    if len(pares) == roi.area:
        raise SelectionError(SelectionCode.NO_UNKNOWNS)

    # Ordenamos cada índice junto con su etiqueta para preservar su correspondencia.
    pares.sort()
    indices = np.array([indice for indice, _ in pares], dtype=np.int64)
    valores = np.array([valor for _, valor in pares], dtype=np.uint8)
    return indices, valores


def preparar_roi(data: DecodedData, selection: Selection) -> PreparedROI:
    """Recorta y normaliza una ROI 2D, conservando su origen y sus semillas."""
    roi, semillas = selection
    if not isinstance(roi, ROISelection) or not isinstance(semillas, SeedSelection):
        raise SelectionError(
            SelectionCode.INVALID_ROI,
            "Se requiere una selección 2D para preparar esta región.",
        )

    # El contrato comprueba que el modo coincida y que la ROI quepa en la imagen.
    try:
        forma_roi(data.geometry, roi)
    except ValueError as error:
        raise SelectionError(SelectionCode.INVALID_ROI, str(error)) from error

    indices, valores = _semillas_locales(roi, semillas)

    # NumPy usa primero filas (y) y después columnas (x).
    recorte = data.intensities[roi.y_min : roi.y_max, roi.x_min : roi.x_max]

    # Una copia permite normalizar sin modificar las intensidades originales.
    trabajo = recorte.astype(np.float64, copy=True)
    registro = NormalizationRecord(
        minimum=float(trabajo.min()),
        maximum=float(trabajo.max()),
    )

    if registro.constant_intensity:
        pixeles = np.zeros(recorte.shape, dtype=np.float32)
    else:
        trabajo -= registro.minimum
        trabajo /= registro.maximum - registro.minimum
        pixeles = trabajo.astype(np.float32)

    imagen_preparada = ImageData(
        pixels=pixeles,
        source_format=data.geometry.source_format,
        normalization=registro.policy,
    )

    return PreparedROI(
        geometry=data.geometry,
        roi=roi,
        normalized=imagen_preparada,
        normalization_record=registro,
        seed_flat_indices=indices,
        seed_values=valores,
    )
