"""Pruebas del recorte 2D, su normalización y la posición local de las semillas."""

from io import BytesIO

import numpy as np
from PIL import Image

from capa_3_traduccion.api_publica import leer_datos
from capa_3_traduccion.preparacion_roi import preparar_roi
from contratos.admision import DataReadLimits
from contratos.geometria import InputMode
from contratos.imagen import ImageData, ROISelection, Seed, SeedLabel, SeedSelection


def test_preparar_roi_recorta_normaliza_y_ubica_las_semillas() -> None:
    """Comprueba qué píxeles entran al recorte y dónde quedan las dos marcas."""
    original = np.array(
        [
            [0, 0, 0, 0, 0],
            [0, 0, 20, 30, 40],
            [0, 0, 50, 60, 70],
            [255, 0, 0, 0, 0],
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

    # x indica la columna e y la fila. Los límites máximos son exclusivos.
    roi = ROISelection(x_min=2, y_min=1, x_max=5, y_max=3)
    semillas = SeedSelection(
        seeds=(
            Seed(x=3, y=2, label=SeedLabel.FOREGROUND),
            Seed(x=4, y=1, label=SeedLabel.BACKGROUND),
        )
    )

    preparada = preparar_roi(datos, (roi, semillas))

    # Dentro del rectángulo, el brillo mínimo es 20 y el máximo es 70.
    assert preparada.normalization_record.minimum == 20
    assert preparada.normalization_record.maximum == 70
    assert isinstance(preparada.normalized, ImageData)
    np.testing.assert_allclose(
        preparada.normalized.pixels,
        [[0.0, 0.2, 0.4], [0.6, 0.8, 1.0]],
    )

    # Al numerar el recorte por filas, el fondo queda en 2 y el primer plano en 4.
    np.testing.assert_array_equal(preparada.seed_flat_indices, [2, 4])
    np.testing.assert_array_equal(preparada.seed_values, [0, 1])
