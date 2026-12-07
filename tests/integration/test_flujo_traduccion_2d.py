"""Prueba el flujo público de Traducción 2D desde un PNG hasta la máscara de la ROI."""

from io import BytesIO

import numpy as np
from PIL import Image

from capa_3_traduccion.api_publica import (
    construir_sistema,
    leer_datos,
    preparar_roi,
    previsualizar,
    reconstruir,
)
from contratos.admision import DataReadLimits
from contratos.geometria import InputMode
from contratos.imagen import ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import ModelConfig
from contratos.resultados import SolverResult, SolverStatus
from contratos.solver import SolverMethod


def test_flujo_publico_desde_png_hasta_mascara_2d() -> None:
    """Verifica que el sistema y su contexto permiten reconstruir el recorte elegido."""
    # 1. El usuario sube una imagen. La región que elegirá está abajo a la derecha.
    original = np.array(
        [
            [0, 0, 255],
            [0, 80, 80],
            [0, 80, 80],
        ],
        dtype=np.uint8,
    )
    archivo = BytesIO()
    Image.fromarray(original).save(archivo, format="PNG")
    limites = DataReadLimits(
        max_decompressed_bytes=4096,
        max_axis_length=10,
        max_domain_elements=100,
    )
    datos = leer_datos(archivo.getvalue(), InputMode.TWO_D, limits=limites)

    # 2. La vista muestra la imagen completa. En este ejemplo ya abarca de 0 a 255.
    vista = previsualizar(datos)
    np.testing.assert_array_equal(vista.uint8_view, original)

    # 3. El usuario marca el rectángulo y dos semillas en coordenadas de la imagen.
    roi = ROISelection(x_min=1, y_min=1, x_max=3, y_max=3)
    semillas = SeedSelection(
        seeds=(
            Seed(x=1, y=1, label=SeedLabel.BACKGROUND),
            Seed(x=2, y=1, label=SeedLabel.FOREGROUND),
        )
    )
    preparada = preparar_roi(datos, (roi, semillas))
    armado = construir_sistema(preparada, ModelConfig(beta=2.0, threshold=0.5))

    # 4. Comprobamos que la solución conocida satisface el sistema recién construido.
    solucion = np.array([1 / 3, 2 / 3], dtype=np.float64)
    np.testing.assert_allclose(armado.system.A @ solucion, armado.system.b, atol=1e-12)

    # Simulamos la respuesta del solver para probar la integración dentro de Traducción.
    respuesta = SolverResult(
        method=SolverMethod.SOR,
        status=SolverStatus.CONVERGED,
        solution=solucion,
        iterations=0,
        sweeps=0,
        initial_residual=0.0,
        final_residual=0.0,
        residual_history=(0.0,),
        elapsed_seconds=0.0,
        omega_used=1.0,
        rtol=1e-6,
        atol=0.0,
        max_iterations=100,
        stopping_threshold=1e-6,
        initialization="provided",
    )

    # 5. Usamos el contexto que realmente produjo el constructor.
    resultado = reconstruir(armado.context, respuesta)

    assert resultado.roi == roi
    np.testing.assert_allclose(
        resultado.probability_map,
        [[0.0, 1.0], [1 / 3, 2 / 3]],
    )
    np.testing.assert_array_equal(
        resultado.mask,
        [[False, True], [False, True]],
    )
