"""Previsualización de imágenes y volúmenes a partir de sus intensidades originales."""

import numpy as np

from contratos.datos import DecodedData, PreviewData

from .normalizacion import normalizar_minmax

_VERSION_PREPARACION = "1"
_BRILLO_MAXIMO = 255


def previsualizar(data: DecodedData) -> PreviewData:
    """Genera una vista uint8 usando el mínimo y el máximo del dominio completo."""
    escala, minimo, maximo = normalizar_minmax(data.intensities)
    escala *= _BRILLO_MAXIMO
    np.rint(escala, out=escala)
    vista = escala.astype(np.uint8)

    return PreviewData(
        geometry=data.geometry,
        uint8_view=vista,
        display_min=minimo,
        display_max=maximo,
        input_id=data.source_digest,
        preparation_version=_VERSION_PREPARACION,
    )
