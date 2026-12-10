"""Pruebas de construcción del sistema lineal a partir de una ROI volumétrica."""

import nibabel as nib
import numpy as np

from capa_3_traduccion.api_publica import construir_sistema, leer_datos, preparar_roi
from contratos.admision import DataReadLimits
from contratos.geometria import InputMode
from contratos.imagen import SeedLabel
from contratos.reconstruccion import ModelConfig
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection


def test_construir_sistema_3d_conecta_voxeles_entre_cortes() -> None:
    """Comprueba las cuatro ecuaciones del recorte y el orden de las incógnitas."""
    original = np.arange(24, dtype=np.int16).reshape((2, 3, 4))
    imagen = nib.Nifti1Image(original, np.eye(4))
    imagen.header.set_xyzt_units("mm")
    limites = DataReadLimits(
        max_axis_length=4,
        max_domain_elements=24,
        max_decompressed_bytes=4096,
    )
    datos = leer_datos(imagen.to_bytes(), InputMode.THREE_D, limits=limites)

    # Es el mismo recorte desplazado que comprobamos en la terminal.
    roi = ROI3DSelection(i_min=1, j_min=1, k_min=1, i_max=2, j_max=3, k_max=4)
    semillas = Seed3DSelection(
        seeds=(
            Seed3D(i=1, j=2, k=1, label=SeedLabel.FOREGROUND),
            Seed3D(i=1, j=1, k=3, label=SeedLabel.BACKGROUND),
        )
    )
    preparada = preparar_roi(datos, (roi, semillas))
    resultado = construir_sistema(preparada, ModelConfig(beta=0.0))

    # Las filas corresponden a los vóxeles locales 0, 1, 4 y 5.
    np.testing.assert_array_equal(resultado.context.unknown_flat_indices, [0, 1, 4, 5])
    np.testing.assert_array_equal(
        resultado.system.A.toarray(),
        [
            [2, -1, 0, 0],
            [-1, 3, -1, 0],
            [0, -1, 3, -1],
            [0, 0, -1, 2],
        ],
    )
    np.testing.assert_array_equal(resultado.system.b, [1, 0, 1, 0])
