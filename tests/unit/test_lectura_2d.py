from hashlib import sha256
from io import BytesIO
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from capa_3_traduccion.lectura_2d import leer_png_gris_bytes
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.geometria import InputMode


@pytest.fixture
def png_de_seis_pixeles() -> bytes:
    pixeles = np.array([[0, 80, 255], [10, 100, 200]], dtype=np.uint8)
    with BytesIO() as archivo:
        Image.fromarray(pixeles).save(archivo, format="PNG")
        return archivo.getvalue()


def test_lee_png_y_conserva_los_brillos(png_de_seis_pixeles: bytes) -> None:
    limites = DataReadLimits(
        max_decompressed_bytes=64,
        max_axis_length=3,
        max_domain_elements=6,
    )

    datos = leer_png_gris_bytes(png_de_seis_pixeles, limits=limites)

    assert datos.geometry.mode == InputMode.TWO_D
    assert datos.geometry.source_format == "PNG"
    assert datos.geometry.original_shape == datos.geometry.work_shape == (2, 3)
    assert datos.intensities.dtype == np.uint8
    np.testing.assert_array_equal(datos.intensities, [[0, 80, 255], [10, 100, 200]])
    assert datos.source_digest == sha256(png_de_seis_pixeles).hexdigest()


def test_rechaza_seis_pixeles_si_el_limite_es_cinco(png_de_seis_pixeles: bytes) -> None:
    limites = DataReadLimits(
        max_decompressed_bytes=64,
        max_axis_length=3,
        max_domain_elements=5,
    )

    with (
        patch("capa_3_traduccion.lectura_2d.Image.open") as abrir,
        pytest.raises(DataReadError) as error,
    ):
        leer_png_gris_bytes(png_de_seis_pixeles, limits=limites)

    assert error.value.code == DataReadCode.DECOMPRESSED_LIMIT
    abrir.assert_not_called()


@pytest.mark.parametrize(
    ("limite_eje", "limite_bytes"),
    [
        pytest.param(2, 64, id="ancho-supera-el-limite"),
        pytest.param(3, 5, id="pixeles-superan-el-limite-de-bytes"),
    ],
)
def test_rechaza_antes_de_abrir_por_eje_o_bytes(
    png_de_seis_pixeles: bytes,
    limite_eje: int,
    limite_bytes: int,
) -> None:
    limites = DataReadLimits(
        max_axis_length=limite_eje,
        max_decompressed_bytes=limite_bytes,
        max_domain_elements=6,
    )

    with (
        patch("capa_3_traduccion.lectura_2d.Image.open") as abrir,
        pytest.raises(DataReadError) as error,
    ):
        leer_png_gris_bytes(png_de_seis_pixeles, limits=limites)

    assert error.value.code == DataReadCode.DECOMPRESSED_LIMIT
    abrir.assert_not_called()
