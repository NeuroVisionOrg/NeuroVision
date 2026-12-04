"""Preparación de regiones 2D y 3D y sus semillas para construir el sistema."""

import numpy as np
from numpy.typing import NDArray

from contratos.datos import DecodedData
from contratos.fallos_segmentacion import SelectionCode, SelectionError
from contratos.imagen import ImageData, ROISelection, SeedLabel, SeedSelection
from contratos.reconstruccion import NormalizationRecord, PreparedROI, forma_roi
from contratos.seleccion import Selection
from contratos.volumen import ROI3DSelection, Seed3DSelection, VolumeData


def _normalizar_recorte(
    recorte: NDArray[np.generic],
) -> tuple[NDArray[np.float32], NormalizationRecord]:
    """Normaliza el recorte completo entre 0 y 1 y conserva sus brillos extremos."""
    trabajo = recorte.astype(np.float64, copy=True)
    registro = NormalizationRecord(
        minimum=float(trabajo.min()),
        maximum=float(trabajo.max()),
    )

    if registro.constant_intensity:
        return np.zeros(recorte.shape, dtype=np.float32), registro

    trabajo -= registro.minimum
    trabajo /= registro.maximum - registro.minimum
    return trabajo.astype(np.float32), registro


def _indexar_semillas(
    marcas: list[tuple[tuple[int, ...], SeedLabel]],
    forma: tuple[int, ...],
) -> tuple[NDArray[np.int64], NDArray[np.uint8]]:
    """Numera las semillas dentro del recorte en orden C y conserva sus etiquetas."""
    pares: list[tuple[int, int]] = []

    for posicion, etiqueta in marcas:
        if any(
            not 0 <= indice < longitud for indice, longitud in zip(posicion, forma, strict=True)
        ):
            raise SelectionError(SelectionCode.SEED_OUT_OF_BOUNDS)

        indice_plano = int(np.ravel_multi_index(posicion, forma, order="C"))
        valor = int(etiqueta == SeedLabel.FOREGROUND)
        pares.append((indice_plano, valor))

    if len(pares) == int(np.prod(forma)):
        raise SelectionError(SelectionCode.NO_UNKNOWNS)

    # Se ordenan los pares juntos para mantener cada etiqueta con su posición.
    pares.sort()
    indices = np.array([indice for indice, _ in pares], dtype=np.int64)
    valores = np.array([valor for _, valor in pares], dtype=np.uint8)
    return indices, valores


def preparar_roi(data: DecodedData, selection: Selection) -> PreparedROI:
    """Recorta las intensidades originales y convierte las semillas a índices locales."""
    roi, semillas = selection

    try:
        forma = forma_roi(data.geometry, roi)
    except ValueError as error:
        raise SelectionError(SelectionCode.INVALID_ROI, str(error)) from error

    marcas: list[tuple[tuple[int, ...], SeedLabel]]
    normalizado: ImageData | VolumeData

    if isinstance(roi, ROISelection) and isinstance(semillas, SeedSelection):
        # La interfaz marca (x, y). La matriz 2D se accede como [fila, columna].
        marcas = [((s.y - roi.y_min, s.x - roi.x_min), s.label) for s in semillas.seeds]
        indices, valores = _indexar_semillas(marcas, forma)
        recorte = data.intensities[roi.y_min : roi.y_max, roi.x_min : roi.x_max]
        pixeles, registro = _normalizar_recorte(recorte)
        normalizado = ImageData(
            pixels=pixeles,
            source_format=data.geometry.source_format,
            normalization=registro.policy,
        )

    elif isinstance(roi, ROI3DSelection) and isinstance(semillas, Seed3DSelection):
        # Las semillas 3D ya vienen en índices [i, j, k] del volumen de trabajo.
        marcas = [
            ((s.i - roi.i_min, s.j - roi.j_min, s.k - roi.k_min), s.label) for s in semillas.seeds
        ]
        indices, valores = _indexar_semillas(marcas, forma)
        recorte = data.intensities[
            roi.i_min : roi.i_max,
            roi.j_min : roi.j_max,
            roi.k_min : roi.k_max,
        ]
        voxeles, registro = _normalizar_recorte(recorte)
        normalizado = VolumeData(
            voxels=voxeles,
            source_format=data.geometry.source_format,
            normalization=registro.policy,
            geometry=data.geometry,
            roi_origin=roi.origin,
        )

    else:
        raise SelectionError(
            SelectionCode.INVALID_ROI,
            "La región y sus semillas deben pertenecer al mismo modo.",
        )

    return PreparedROI(
        geometry=data.geometry,
        roi=roi,
        normalized=normalizado,
        normalization_record=registro,
        seed_flat_indices=indices,
        seed_values=valores,
    )
