"""Residuo y criterio de parada comunes a la capa de métodos.

El criterio es el acordado en ``docs/contratos.md``:
``||b - A x||_2 <= max(atol, rtol * ||b||_2)``.

Las dos normas se calculan escaladas (``norma_euclidea``) para que valores muy grandes no
desborden a infinito ni valores muy pequeños se pierdan como cero. Sin esa protección, un
residuo diminuto pero no nulo podría reportarse como 0 y declarar una convergencia falsa.
"""

from math import isfinite

import numpy as np
from numpy.typing import NDArray

from contratos.sistema import LinearSystem


def norma_euclidea(v: NDArray[np.float64]) -> float:
    """Norma euclídea escalada: ``m * sqrt(suma((v_i / m)^2))`` con ``m = max |v_i|``.

    Al dividir entre ``m`` cada término queda entre 0 y 1, así que su cuadrado no desborda
    ni subdesborda. Si ``v`` tiene un valor no finito, el resultado tampoco es finito.
    """
    escala, raiz = _escala_y_raiz(v)
    return escala * raiz


def _escala_y_raiz(v: NDArray[np.float64]) -> tuple[float, float]:
    """Separa la norma en ``m = max |v_i|`` y ``raiz = sqrt(suma((v_i / m)^2))``."""
    if v.size == 0:
        return 0.0, 1.0
    escala = float(np.max(np.abs(v)))
    if escala == 0.0 or not isfinite(escala):
        return escala, 1.0
    return escala, float(np.sqrt(np.sum(np.square(v / escala))))


def norma_residuo(sistema: LinearSystem, x: NDArray[np.float64]) -> float:
    """Norma euclídea de ``b - A x`` calculada sobre el sistema original."""
    if x.shape != sistema.b.shape:
        raise ValueError("x debe tener una entrada por incógnita")
    residuo = sistema.b - sistema.A @ x
    return norma_euclidea(residuo)


def umbral_parada(sistema: LinearSystem, rtol: float, atol: float) -> float:
    """Valor del residuo por debajo del cual una iteración se considera convergente.

    Si ``||b||`` es representable se usa ``rtol * ||b||`` con el mismo valor float64 que
    tendrá el residuo inicial con x0 = 0 (coherencia AUD02). Si ``||b||`` desborda pero
    ``rtol * ||b||`` cabe en float64, se calcula escalado como ``(rtol * m) * raiz``
    (MT-AUD-06).
    """
    norma_b = norma_euclidea(sistema.b)
    if isfinite(norma_b):
        return max(atol, rtol * norma_b)
    escala, raiz = _escala_y_raiz(sistema.b)
    return max(atol, (rtol * escala) * raiz)


def es_finito(valor: float) -> bool:
    """Indica si un residuo sigue siendo un número válido."""
    return bool(np.isfinite(valor))
