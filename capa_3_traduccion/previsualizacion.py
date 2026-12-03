"""Previsualización de imágenes y volúmenes a partir de sus intensidades originales."""

from math import isfinite

import numpy as np

from contratos.datos import DecodedData, PreviewData

_VERSION_PREPARACION = "1"
_BRILLO_MAXIMO = 255


def previsualizar(data: DecodedData) -> PreviewData:
    """Genera una vista uint8 usando el mínimo y el máximo del dominio completo."""
    intensidades = data.intensities
    minimo_original = intensidades.min()
    maximo_original = intensidades.max()

    minimo = float(minimo_original)
    maximo = float(maximo_original)

    if not isfinite(minimo) or not isfinite(maximo):
        raise ValueError("El rango de visualización debe ser finito.")

    if minimo_original == maximo_original:
        # Una imagen uniforme se representa con una vista de ceros.
        vista = np.zeros(intensidades.shape, dtype=np.uint8)
    else:
        rango = maximo - minimo
        if not isfinite(rango) or rango <= 0:
            raise ValueError("El rango de visualización no se puede representar en float64.")

        # Trabajamos sobre una copia para conservar los brillos de DecodedData.
        escala = intensidades.astype(np.float64, copy=True)
        escala -= minimo
        escala /= rango
        escala *= _BRILLO_MAXIMO

        # Redondeo al entero más cercano. Los empates van al entero par.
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
