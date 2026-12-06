"""Min-max compartido por la vista del dominio y la preparación de su recorte."""

from math import isfinite

import numpy as np
from numpy.typing import NDArray

from contratos.admision import DataReadCode, DataReadError


def normalizar_minmax(
    valores: NDArray[np.generic],
) -> tuple[NDArray[np.float64], float, float]:
    """Calcula diferencias enteras exactas antes de pasar a la escala de trabajo.

    Los contratos publican los extremos en float64. Si un extremo entero no
    cabe exactamente, rechazamos el rango en vez de registrar límites falsos.
    """
    bajo, alto = valores.min(), valores.max()
    minimo, maximo = float(bajo), float(alto)
    if not isfinite(maximo - minimo):
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)

    if valores.dtype.kind in "iu":
        inicio, fin = int(bajo), int(alto)
        if int(minimo) != inicio or int(maximo) != fin:
            raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
        # La resta modular en uint64 es la distancia exacta al mínimo,
        # incluso cuando una ROI int64 cruza de valores negativos a positivos.
        desplazados = valores.astype(np.uint64, copy=True)
        np.subtract(desplazados, np.asarray(bajo).astype(np.uint64), out=desplazados)
        trabajo = desplazados.astype(np.float64)
        rango = float(fin - inicio)
    else:
        trabajo = valores.astype(np.float64, copy=True)
        trabajo -= minimo
        rango = maximo - minimo

    if rango:
        trabajo /= rango
    return trabajo, minimo, maximo
