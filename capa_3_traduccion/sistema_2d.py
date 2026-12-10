from collections.abc import Iterator
from math import exp, isfinite

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import csr_array, lil_array
from scipy.sparse.csgraph import connected_components

from contratos.fallos_segmentacion import SystemBuildCode, SystemBuildError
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


Posicion = tuple[int, int]
_DIMENSIONES = 2


def _es_entero(valor: object) -> bool:
    return isinstance(valor, (int, np.integer)) and not isinstance(valor, bool)


def _es_real_finito(valor: object) -> bool:
    return (
        isinstance(valor, (int, float, np.integer, np.floating))
        and not isinstance(valor, bool)
        and isfinite(valor)
    )


def _validar_forma(forma: tuple[int, ...]) -> None:
    if len(forma) != _DIMENSIONES or any(not _es_entero(eje) or eje <= 0 for eje in forma):
        raise ValueError("Se esperaba una región 2D no vacía.")


def _validar_intervalo(valores: NDArray[np.float32] | NDArray[np.float64]) -> None:
    if valores.dtype.kind not in "iuf" or not np.isfinite(valores).all():
        raise ValueError("Solo se admiten valores reales finitos.")
    if np.any(valores < 0) or np.any(valores > 1):
        raise ValueError("Los valores deben pertenecer al intervalo [0, 1].")


def _validar_posicion(posicion: Posicion, forma: Posicion) -> None:
    if not isinstance(posicion, tuple) or len(posicion) != _DIMENSIONES:
        raise ValueError("Se esperaba una posición (fila, columna).")
    if any(not _es_entero(i) or not 0 <= i < n for i, n in zip(posicion, forma, strict=True)):
        raise ValueError("Coordenada no entera o fuera de la imagen.")


def _validar_semillas(semillas: dict[Posicion, int], forma: Posicion) -> None:
    for posicion, etiqueta in semillas.items():
        _validar_posicion(posicion, forma)
        if not _es_entero(etiqueta) or etiqueta not in (0, 1):
            raise ValueError("Las etiquetas deben ser enteros 0 o 1.")
    if 1 not in semillas.values():
        raise ValueError("Falta una semilla de zona de interés.")
    if 0 not in semillas.values():
        raise ValueError("Falta una semilla de fondo.")
    if len(semillas) == forma[0] * forma[1]:
        raise ValueError("Se necesita al menos una incógnita.")


def peso_entre_vecinos(intensidad_a: float, intensidad_b: float, beta: float) -> float:
    """Calcula el peso entre dos píxeles vecinos con intensidades normalizadas."""
    diferencia = float(intensidad_a) - float(intensidad_b)
    peso = exp(-float(beta) * diferencia**2)
    if not isfinite(peso) or peso <= 0:
        raise SystemBuildError(SystemBuildCode.INVALID_WEIGHTS)
    return peso


def _unidades_binarias(valor: float) -> int:
    """Expresa un float64 finito en unidades de 2**-1074, sin redondear."""
    numerador, denominador = valor.as_integer_ratio()
    return numerador << (1075 - denominador.bit_length())


def _validar_sistema_representado(matriz: csr_array) -> None:
    """Certifica cada componente de la CSR simétrica construida con pesos positivos."""
    cantidad, componente = connected_components(matriz, directed=False)
    tamanos = np.bincount(componente, minlength=cantidad)
    anclas = [0] * cantidad
    perdidas = [0] * cantidad
    arista_minima: list[int | None] = [None] * cantidad

    for fila, etiqueta in enumerate(componente):
        grupo = int(etiqueta)
        margen = 0
        inicio, fin = matriz.indptr[fila : fila + 2]

        for k in range(inicio, fin):
            valor = _unidades_binarias(float(matriz.data[k]))
            margen += valor

            if matriz.indices[k] != fila:
                peso = -valor
                anterior = arista_minima[grupo]
                if anterior is None or peso < anterior:
                    arista_minima[grupo] = peso

        anclas[grupo] = max(anclas[grupo], margen)
        perdidas[grupo] += max(0, -margen)

    for grupo, ancla in enumerate(anclas):
        arista = arista_minima[grupo]
        respaldo = ancla if arista is None else min(ancla, arista)

        # Un camino desde el ancla tiene como máximo n-1 aristas.
        # Cauchy-Schwarz acota x_i² por n * energía / respaldo.
        if respaldo <= int(tamanos[grupo]) * perdidas[grupo]:
            raise SystemBuildError(SystemBuildCode.INVALID_SYSTEM)


def construir_sistema_2d(
    imagen: NDArray[np.float32] | NDArray[np.float64],
    semillas: dict[tuple[int, int], int],
    beta: float,
) -> LinearSystem:
    """La cuadrícula completa con aristas positivas conecta cada incógnita a las semillas."""
    _validar_forma(imagen.shape)
    _validar_intervalo(imagen)
    if not _es_real_finito(beta) or beta < 0:
        raise ValueError("Beta debe ser real, finito y no negativo.")

    alto, ancho = imagen.shape
    _validar_semillas(semillas, (alto, ancho))
    fila_de = indexar_incognitas_2d(alto, ancho, semillas)
    cantidad = len(fila_de)
    matriz = lil_array((cantidad, cantidad), dtype=np.float64)
    vector = np.zeros(cantidad, dtype=np.float64)

    # Cada pareja comparte un único peso para los dos sentidos.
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

    sistema = LinearSystem(A=matriz.tocsr(), b=vector)
    _validar_sistema_representado(sistema.A)
    return sistema


def reconstruir_probabilidades_2d(
    forma: tuple[int, int],
    semillas: dict[tuple[int, int], int],
    fila_de: dict[tuple[int, int], int],
    x: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Coloca las semillas y la solución del sistema en su posición del recorte."""
    _validar_forma(forma)
    _validar_semillas(semillas, forma)
    if len(semillas) + len(fila_de) != forma[0] * forma[1]:
        raise ValueError("La partición debe cubrir todo el recorte.")

    for posicion, fila in fila_de.items():
        _validar_posicion(posicion, forma)
        if posicion in semillas or not _es_entero(fila) or not 0 <= fila < len(fila_de):
            raise ValueError("La posición o su fila es inválida.")

    if len(set(fila_de.values())) != len(fila_de):
        raise ValueError("Hay filas repetidas en la correspondencia.")
    if x.dtype != np.float64 or x.shape != (len(fila_de),):
        raise ValueError("Se necesita un valor de x por cada píxel desconocido.")

    _validar_intervalo(x)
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
    _validar_forma(probabilidades.shape)
    _validar_intervalo(probabilidades)
    if not _es_real_finito(umbral) or not 0 < umbral < 1:
        raise ValueError("El umbral debe estar entre 0 y 1, sin incluir los extremos.")
    return probabilidades >= umbral
