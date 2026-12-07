"""Pruebas de construcción del sistema lineal a partir de una región 2D preparada."""

from io import BytesIO

import numpy as np
from PIL import Image

from capa_3_traduccion.api_publica import leer_datos
from capa_3_traduccion.construccion import construir_sistema
from capa_3_traduccion.preparacion_roi import preparar_roi
from contratos.admision import DataReadLimits
from contratos.geometria import InputMode
from contratos.imagen import ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import ModelConfig


def test_construir_sistema_asigna_una_ecuacion_a_cada_pixel_desconocido() -> None:
    """Comprueba A, b y la posición del píxel al que corresponde cada ecuación."""
    archivo = BytesIO()
    Image.new("L", (2, 2), color=80).save(archivo, format="PNG")
    limites = DataReadLimits(
        max_decompressed_bytes=4096,
        max_axis_length=10,
        max_domain_elements=100,
    )
    datos = leer_datos(archivo.getvalue(), InputMode.TWO_D, limits=limites)

    roi = ROISelection(x_min=0, y_min=0, x_max=2, y_max=2)
    semillas = SeedSelection(
        seeds=(
            Seed(x=0, y=0, label=SeedLabel.BACKGROUND),
            Seed(x=1, y=0, label=SeedLabel.FOREGROUND),
        )
    )
    preparada = preparar_roi(datos, (roi, semillas))
    resultado = construir_sistema(preparada, ModelConfig(beta=2.0))

    # Primera fila: 2C - D = 0. Segunda fila: -C + 2D = 1.
    np.testing.assert_array_equal(resultado.system.A.toarray(), [[2, -1], [-1, 2]])
    np.testing.assert_array_equal(resultado.system.b, [0, 1])

    # Numerando por filas desde cero, C ocupa la posición 2 y D la posición 3.
    np.testing.assert_array_equal(resultado.context.unknown_flat_indices, [2, 3])
