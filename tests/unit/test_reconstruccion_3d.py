"""Prueba la reconstrucción de una máscara 3D a partir de una solución conocida."""

import nibabel as nib
import numpy as np

from capa_3_traduccion.api_publica import (
    construir_sistema,
    leer_datos,
    preparar_roi,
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


def test_reconstruir_3d_devuelve_cada_valor_a_su_voxel() -> None:
    """Comprueba las probabilidades, las semillas y la máscara de un recorte desplazado."""
    original = np.arange(24, dtype=np.int16).reshape((2, 3, 4))
    imagen = nib.Nifti1Image(original, np.eye(4))
    imagen.header.set_xyzt_units("mm")

    limites = DataReadLimits(
        max_axis_length=4,
        max_domain_elements=24,
        max_decompressed_bytes=4096,
    )
    datos = leer_datos(imagen.to_bytes(), InputMode.THREE_D, limits=limites)

    roi = ROI3DSelection(i_min=1, j_min=1, k_min=1, i_max=2, j_max=3, k_max=4)
    semillas = Seed3DSelection(
        seeds=(
            Seed3D(i=1, j=2, k=1, label=SeedLabel.FOREGROUND),
            Seed3D(i=1, j=1, k=3, label=SeedLabel.BACKGROUND),
        )
    )
    preparada = preparar_roi(datos, (roi, semillas))
    armado = construir_sistema(preparada, ModelConfig(beta=0.0, threshold=0.5))

    # Las cuatro filas corresponden a los vóxeles locales 0, 1, 4 y 5.
    solucion = np.array([5 / 7, 3 / 7, 4 / 7, 2 / 7], dtype=np.float64)
    residuo = float(np.linalg.norm(armado.system.b - armado.system.A @ solucion))
    assert residuo < 1e-12

    # Simulamos que el solver recibió la solución correcta como punto inicial.
    # Por eso el resultado es convergente desde la iteración cero.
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
    assert resultado.geometry is datos.geometry

    # La semilla 2 conserva el valor 0 y la semilla 3 conserva el valor 1.
    np.testing.assert_allclose(
        resultado.probability_map,
        [[[5 / 7, 3 / 7, 0.0], [1.0, 4 / 7, 2 / 7]]],
    )
    np.testing.assert_array_equal(
        resultado.mask,
        [[[True, False, False], [True, True, False]]],
    )
    assert resultado.touches_boundary
