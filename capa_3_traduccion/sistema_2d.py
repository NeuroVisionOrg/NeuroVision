from collections.abc import Iterator
from math import exp

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import lil_array

from contratos.sistema import LinearSystem


def pares_vecinos_2d(alto: int, ancho: int) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
    """Genera cada pareja de píxeles que comparte un lado en la región."""
    for fila in range(alto):
        for columna in range(ancho):
            actual = (fila, columna)

            if columna + 1 < ancho:
                yield actual, (fila, columna + 1)

            if fila + 1 < alto:
                yield actual, (fila + 1, columna)


def indexar_incognitas_2d(
    alto: int,
    ancho: int,
    semillas: dict[tuple[int, int], int],
) -> dict[tuple[int, int], int]:
    """Asigna una fila del sistema a cada píxel sin semilla."""
    fila_de: dict[tuple[int, int], int] = {}

    for fila in range(alto):
        for columna in range(ancho):
            posicion = (fila, columna)
            if posicion not in semillas:
                fila_de[posicion] = len(fila_de)

    return fila_de


def peso_entre_vecinos(intensidad_a: float, intensidad_b: float, beta: float) -> float:
    """Calcula el peso entre dos píxeles vecinos con intensidades normalizadas."""
    diferencia = intensidad_a - intensidad_b
    return exp(-beta * diferencia**2)


def construir_sistema_2d(
    imagen: NDArray[np.float64],
    semillas: dict[tuple[int, int], int],
    beta: float,
) -> LinearSystem:
    """Construye el sistema ponderado de una región 2D con intensidades normalizadas."""
    # 1. Reservar una fila por cada píxel cuyo resultado desconocemos.
    if 1 not in semillas.values():
        raise ValueError("Falta una semilla de zona de interés.")
    if 0 not in semillas.values():
        raise ValueError("Falta una semilla de fondo.")
    alto, ancho = imagen.shape
    for fila, columna in semillas:
        if not (0 <= fila < alto and 0 <= columna < ancho):
            raise ValueError("Hay una semilla fuera de la imagen.")
    fila_de = indexar_incognitas_2d(alto, ancho, semillas)
    cantidad = len(fila_de)
    matriz = lil_array((cantidad, cantidad), dtype=np.float64)
    vector = np.zeros(cantidad, dtype=np.float64)

    # 2. Calcular una sola vez el peso de cada conexión.
    for p, q in pares_vecinos_2d(alto, ancho):
        peso = peso_entre_vecinos(imagen[p], imagen[q], beta)

        for actual, vecino in ((p, q), (q, p)):
            if actual in semillas:
                continue

            fila = fila_de[actual]
            matriz[fila, fila] += peso

            if vecino in semillas:
                vector[fila] += peso * semillas[vecino]
            else:
                columna = fila_de[vecino]
                matriz[fila, columna] = -peso

    # 3. Entregar A y b en el formato acordado con Métodos Numéricos.
    return LinearSystem(A=matriz.tocsr(), b=vector)


def reconstruir_probabilidades_2d(
    forma: tuple[int, int],
    semillas: dict[tuple[int, int], int],
    fila_de: dict[tuple[int, int], int],
    x: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Coloca las semillas y la solución del sistema en su posición del recorte."""
    if x.shape != (len(fila_de),):
        raise ValueError("Se necesita un valor de x por cada píxel desconocido.")

    probabilidades = np.zeros(forma, dtype=np.float64)

    for posicion, etiqueta in semillas.items():
        probabilidades[posicion] = etiqueta

    for posicion, fila in fila_de.items():
        probabilidades[posicion] = x[fila]

    return probabilidades


def crear_mascara_2d(
    probabilidades: NDArray[np.float64],
    umbral: float,
) -> NDArray[np.bool_]:
    """Marca los píxeles cuya probabilidad alcanza o supera el umbral."""
    return probabilidades >= umbral
