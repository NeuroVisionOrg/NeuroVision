"""Prueba el flujo público de Traducción 3D desde un NIfTI comprimido hasta su máscara."""

from gzip import compress
from itertools import product
from math import log

import nibabel as nib
import numpy as np

from capa_3_traduccion.api_publica import (
    construir_sistema,
    leer_datos,
    preparar_roi,
    previsualizar,
    reconstruir,
)
from contratos.admision import DataReadLimits
from contratos.geometria import InputMode
from contratos.imagen import SeedLabel
from contratos.reconstruccion import ModelConfig
from contratos.resultados import SolverResult, SolverStatus
from contratos.segmentacion import VolumeSegmentationResult
from contratos.solver import SolverMethod
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection


def test_flujo_3d_contraste_entre_cortes_y_mascara_final() -> None:
    """Comprueba la vista, los seis vecinos del centro y su posición en la máscara."""
    # El centro está en (2, 2, 2). La semilla brillante está en el corte siguiente.
    intensidades = np.zeros((5, 5, 5), dtype=np.int16)
    centro = (2, 2, 2)
    interes = (2, 2, 3)
    intensidades[interes] = 100
    intensidades[0, 0, 0] = 200  # Fuera de la ROI, pero visible en la vista previa.

    imagen = nib.Nifti1Image(intensidades, np.eye(4))
    imagen.header.set_xyzt_units("mm")
    limites = DataReadLimits(
        max_axis_length=5,
        max_domain_elements=125,
        max_decompressed_bytes=4096,
    )

    datos = leer_datos(compress(imagen.to_bytes()), InputMode.THREE_D, limits=limites)
    vista = previsualizar(datos)

    # La vista usa todo el volumen: el brillo 100 está a mitad del rango de 0 a 200.
    assert vista.uint8_view.shape == (5, 5, 5)
    assert vista.uint8_view[interes] == 128
    assert datos.intensities[interes] == 100

    # Elegimos un cubo desplazado. Solo el centro queda como incógnita.
    roi = ROI3DSelection(i_min=1, j_min=1, k_min=1, i_max=4, j_max=4, k_max=4)
    marcas = []
    for posicion in product(range(1, 4), repeat=3):
        if posicion != centro:
            etiqueta = SeedLabel.FOREGROUND if posicion == interes else SeedLabel.BACKGROUND
            marcas.append(Seed3D(*posicion, label=etiqueta))

    preparada = preparar_roi(datos, (roi, Seed3DSelection(seeds=tuple(marcas))))
    assert preparada.normalization_record.minimum == 0.0
    assert preparada.normalization_record.maximum == 100.0

    armado = construir_sistema(preparada, ModelConfig(beta=log(4), threshold=0.5))
    np.testing.assert_array_equal(armado.context.unknown_flat_indices, [13])
    np.testing.assert_allclose(armado.system.A.toarray(), [[5.25]])
    np.testing.assert_allclose(armado.system.b, [0.25])

    # Solución analítica de la única ecuación; el solver real se integra por separado.
    solucion = np.array([1.0 / 21.0], dtype=np.float64)
    residuo = float(np.linalg.norm(armado.system.b - armado.system.A @ solucion))
    assert residuo < 1e-12

    respuesta = SolverResult(
        method=SolverMethod.SOR,
        status=SolverStatus.CONVERGED,
        solution=solucion,
        iterations=0,
        sweeps=0,
        initial_residual=residuo,
        final_residual=residuo,
        residual_history=(residuo,),
        elapsed_seconds=0.0,
        omega_used=1.0,
        rtol=0.0,
        atol=1e-12,
        max_iterations=100,
        stopping_threshold=1e-12,
        initialization="provided",
    )

    resultado = reconstruir(armado.context, respuesta)
    assert isinstance(resultado, VolumeSegmentationResult)
    assert resultado.roi == roi

    # Al restar el origen (1, 1, 1), el centro queda en (1, 1, 1)
    # y la semilla brillante en (1, 1, 2).
    probabilidades_esperadas = np.zeros((3, 3, 3), dtype=np.float64)
    probabilidades_esperadas[1, 1, 1] = 1.0 / 21.0
    probabilidades_esperadas[1, 1, 2] = 1.0
    np.testing.assert_allclose(resultado.probability_map, probabilidades_esperadas)

    mascara_esperada = np.zeros((3, 3, 3), dtype=np.bool_)
    mascara_esperada[1, 1, 2] = True
    np.testing.assert_array_equal(resultado.mask, mascara_esperada)
    assert resultado.touches_boundary
