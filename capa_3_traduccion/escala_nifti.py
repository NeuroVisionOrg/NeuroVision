"""Política de precisión para el escalado lineal declarado en la cabecera NIfTI."""

from fractions import Fraction
from math import frexp, isfinite

import numpy as np
from numpy.typing import NDArray

from contratos.admision import DataReadCode, DataReadError

_BITS_SIGNIFICATIVOS = 53
_MANTISA_POTENCIA_DE_DOS = 0.5


def _comprobar_producto(valores: NDArray[np.generic], pendiente: float) -> None:
    """Comprueba que el producto por la pendiente se puede representar en float64."""
    # En NIfTI-1 la pendiente es float32. Un float32 por otro cabe en
    # float64 por precisión y por exponente, incluidos los subnormales.
    if valores.dtype.kind == "f":
        if valores.dtype.itemsize <= np.dtype(np.float32).itemsize:
            return
        # En float64 solo admitimos escalas que desplazan el exponente.
        if frexp(abs(pendiente))[0] != _MANTISA_POTENCIA_DE_DOS:
            raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
        return

    magnitud = max(abs(int(valores.min())), abs(int(valores.max())))
    numerador = abs(Fraction(pendiente).numerator)
    impar = numerador // (numerador & -numerador)
    if magnitud * impar > 2**_BITS_SIGNIFICATIVOS:
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)


def aplicar_escala(
    valores: NDArray[np.generic], pendiente: float, desplazamiento: float
) -> NDArray[np.float64]:
    """Aplica solo escalas verificables y detecta pérdida incluso al sumar el offset."""
    if not isfinite(pendiente) or not pendiente or not isfinite(desplazamiento):
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
    _comprobar_producto(valores, pendiente)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        producto = np.multiply(valores, pendiente, dtype=np.float64)
        if (
            valores.dtype.kind == "f"
            and valores.dtype.itemsize == np.dtype(np.float64).itemsize
            and not np.array_equal(producto / pendiente, valores)
        ):
            raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
        if not desplazamiento:
            resultado = producto
        else:
            resultado = producto + desplazamiento
            # TwoSum recupera el error de redondeo de la suma en float64.
            parte = resultado - producto
            error = (producto - (resultado - parte)) + (desplazamiento - parte)
            if np.any(error != 0):
                raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
    if not np.isfinite(resultado).all():
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
    return np.asarray(resultado, dtype=np.float64)
