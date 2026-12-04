"""Construcción de sistemas 2D y 3D y su correspondencia con la ROI."""

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import coo_array

from contratos.fallos_segmentacion import SystemBuildCode, SystemBuildError
from contratos.imagen import ImageData
from contratos.reconstruccion import (
    ModelConfig,
    PreparedROI,
    ReconstructionContext,
    SystemBuildResult,
    calcular_digest_sistema,
)
from contratos.sistema import LinearSystem
from contratos.volumen import VolumeData

from .sistema_2d import _validar_sistema_representado, construir_sistema_2d


def _construir_sistema_volumetrico(
    volumen: VolumeData,
    indices_semillas: NDArray[np.int64],
    valores_semillas: NDArray[np.uint8],
    indices_incognitas: NDArray[np.int64],
    beta: float,
) -> LinearSystem:
    """Ensambla A y b conectando los vóxeles que comparten una cara dentro de la ROI."""
    intensidades = volumen.voxels.astype(np.float64, copy=False)
    posiciones = np.arange(intensidades.size, dtype=np.int64).reshape(volumen.shape)

    # Si una posición tiene fila -1, es una semilla con valor conocido.
    cantidad = indices_incognitas.size
    fila_de = np.full(intensidades.size, -1, dtype=np.int64)
    fila_de[indices_incognitas] = np.arange(cantidad, dtype=np.int64)

    etiquetas = np.zeros(intensidades.size, dtype=np.uint8)
    etiquetas[indices_semillas] = valores_semillas

    diagonal = np.zeros(cantidad, dtype=np.float64)
    vector = np.zeros(cantidad, dtype=np.float64)
    filas = []
    columnas = []
    coeficientes = []

    # En cada eje se compara una lámina con la siguiente. Así se visita cada
    # pareja una sola vez y se respeta el borde del recorte.
    for eje in range(intensidades.ndim):
        lado_a = [slice(None)] * intensidades.ndim
        lado_b = lado_a.copy()
        lado_a[eje] = slice(None, -1)
        lado_b[eje] = slice(1, None)
        a = tuple(lado_a)
        b = tuple(lado_b)

        origen = posiciones[a].ravel()
        destino = posiciones[b].ravel()
        diferencia = (intensidades[a] - intensidades[b]).ravel()
        pesos = np.exp(-beta * np.square(diferencia))

        if not np.all(np.isfinite(pesos)) or np.any(pesos <= 0):
            raise SystemBuildError(SystemBuildCode.INVALID_WEIGHTS)

        # Cada pareja aporta el mismo peso a sus dos extremos.
        for actual, vecino in ((origen, destino), (destino, origen)):
            actual_desconocido = fila_de[actual] >= 0
            fila = fila_de[actual[actual_desconocido]]
            vecino_local = vecino[actual_desconocido]
            peso = pesos[actual_desconocido]

            np.add.at(diagonal, fila, peso)

            # Vecino desconocido: su coeficiente va en A.
            columna = fila_de[vecino_local]
            vecino_desconocido = columna >= 0
            filas.append(fila[vecino_desconocido])
            columnas.append(columna[vecino_desconocido])
            coeficientes.append(-peso[vecino_desconocido])

            # Vecino marcado: su valor conocido contribuye al lado derecho b.
            vecino_semilla = ~vecino_desconocido
            aporte = peso[vecino_semilla] * etiquetas[vecino_local[vecino_semilla]]
            np.add.at(vector, fila[vecino_semilla], aporte)

    filas_diagonales = np.arange(cantidad, dtype=np.int64)
    filas.append(filas_diagonales)
    columnas.append(filas_diagonales)
    coeficientes.append(diagonal)

    matriz = coo_array(
        (
            np.concatenate(coeficientes),
            (np.concatenate(filas), np.concatenate(columnas)),
        ),
        shape=(cantidad, cantidad),
    ).tocsr()

    sistema = LinearSystem(A=matriz, b=vector)
    # La comprobación numérica que ya usa 2D trabaja sobre la CSR ensamblada.
    _validar_sistema_representado(sistema.A)
    return sistema


def construir_sistema(
    prepared: PreparedROI,
    model_config: ModelConfig,
) -> SystemBuildResult:
    """Construye el sistema y guarda qué posición de la ROI representa cada fila."""
    normalizado = prepared.normalized

    if isinstance(normalizado, ImageData):
        forma = normalizado.pixels.shape
    elif isinstance(normalizado, VolumeData):
        forma = normalizado.shape
    else:
        raise SystemBuildError(SystemBuildCode.INVALID_SYSTEM)

    # El orden C coincide con la numeración usada al preparar las semillas.
    es_incognita = np.ones(forma, dtype=np.bool_).ravel(order="C")
    es_incognita[prepared.seed_flat_indices] = False
    indices_incognitas = np.flatnonzero(es_incognita).astype(np.int64, copy=False)

    if isinstance(normalizado, ImageData):
        # El constructor 2D existente recibe semillas en (fila, columna).
        ancho = normalizado.width
        semillas_2d = {
            divmod(int(indice), ancho): int(valor)
            for indice, valor in zip(
                prepared.seed_flat_indices,
                prepared.seed_values,
                strict=True,
            )
        }
        sistema = construir_sistema_2d(
            normalizado.pixels,
            semillas_2d,
            beta=model_config.beta,
        )
    else:
        sistema = _construir_sistema_volumetrico(
            normalizado,
            prepared.seed_flat_indices,
            prepared.seed_values,
            indices_incognitas,
            model_config.beta,
        )

    contexto = ReconstructionContext(
        geometry=prepared.geometry,
        roi=prepared.roi,
        shape=forma,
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
