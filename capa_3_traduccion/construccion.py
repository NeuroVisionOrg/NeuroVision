"""Construcción del sistema 2D y de su correspondencia con los píxeles de la ROI."""

import numpy as np

from capa_3_traduccion.sistema_2d import construir_sistema_2d, indexar_incognitas_2d
from contratos.fallos_segmentacion import SystemBuildCode, SystemBuildError
from contratos.imagen import ImageData, ROISelection
from contratos.reconstruccion import (
    ModelConfig,
    PreparedROI,
    ReconstructionContext,
    SystemBuildResult,
    calcular_digest_sistema,
)


def construir_sistema(
    prepared: PreparedROI,
    model_config: ModelConfig,
) -> SystemBuildResult:
    """Construye A y b y registra a qué píxel corresponde cada fila del sistema."""
    if not isinstance(prepared.roi, ROISelection) or not isinstance(prepared.normalized, ImageData):
        raise SystemBuildError(SystemBuildCode.INVALID_SYSTEM)

    imagen = prepared.normalized.pixels
    alto, ancho = imagen.shape

    # PreparedROI guarda cada semilla como un índice local.
    # El constructor 2D existente usa coordenadas (fila, columna).
    semillas: dict[tuple[int, int], int] = {}
    for indice, valor in zip(
        prepared.seed_flat_indices,
        prepared.seed_values,
        strict=True,
    ):
        posicion = divmod(int(indice), ancho)
        semillas[posicion] = int(valor)

    sistema = construir_sistema_2d(imagen, semillas, beta=model_config.beta)

    # Usamos la misma regla de numeración que el constructor de A.
    fila_de = indexar_incognitas_2d(alto, ancho, semillas)
    indices_incognitas = np.empty(sistema.n, dtype=np.int64)
    for (fila, columna), fila_sistema in fila_de.items():
        indices_incognitas[fila_sistema] = fila * ancho + columna

    contexto = ReconstructionContext(
        geometry=prepared.geometry,
        roi=prepared.roi,
        shape=(alto, ancho),
        seed_flat_indices=prepared.seed_flat_indices,
        seed_values=prepared.seed_values,
        unknown_flat_indices=indices_incognitas,
        normalization_record=prepared.normalization_record,
        model_config=model_config,
    )

    return SystemBuildResult(
        system=sistema,
        context=contexto,
        system_digest=calcular_digest_sistema(sistema),
    )
