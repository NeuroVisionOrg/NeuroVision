"""Pruebas de lectura de un PNG y generación de su vista previa desde la API pública."""

from io import BytesIO

import numpy as np
from PIL import Image

from capa_3_traduccion.api_publica import leer_datos, previsualizar
from contratos.admision import DataReadLimits
from contratos.geometria import InputMode

"""Comprueba que la vista ajusta el contraste y el lector conserva los brillos originales."""


def test_previsualizar_png_ajusta_contraste_y_conserva_original() -> None:
    # Simulamos un PNG subido por el usuario con cuatro brillos conocidos.
    original = np.array([[20, 40], [60, 80]], dtype=np.uint8)
    archivo = BytesIO()
    Image.fromarray(original).save(archivo, format="PNG")

    limites = DataReadLimits(
        max_decompressed_bytes=4096,
        max_axis_length=10,
        max_domain_elements=100,
    )
    datos = leer_datos(archivo.getvalue(), InputMode.TWO_D, limits=limites)
    vista = previsualizar(datos)

    # Después de crear la vista, los datos originales conservan su brillo.
    np.testing.assert_array_equal(datos.intensities, original)

    # La vista lleva el brillo más oscuro a negro y el más claro a blanco.
    np.testing.assert_array_equal(vista.uint8_view, [[0, 85], [170, 255]])
    assert (vista.display_min, vista.display_max) == (20, 80)

    """Comprueba que un PNG de brillo uniforme produce una vista negra del mismo tamaño."""


def test_previsualizar_png_de_brillo_constante() -> None:
    original = np.full((2, 3), 80, dtype=np.uint8)
    archivo = BytesIO()
    Image.fromarray(original).save(archivo, format="PNG")

    limites = DataReadLimits(
        max_decompressed_bytes=4096,
        max_axis_length=10,
        max_domain_elements=100,
    )
    datos = leer_datos(archivo.getvalue(), InputMode.TWO_D, limits=limites)
    vista = previsualizar(datos)

    np.testing.assert_array_equal(datos.intensities, original)
    np.testing.assert_array_equal(vista.uint8_view, np.zeros_like(original))
    assert (vista.display_min, vista.display_max) == (80, 80)
