from pathlib import Path

import numpy as np
import pytest
from PIL import Image, UnidentifiedImageError

from capa_3_traduccion.imagenes import (
    cargar_imagen_gris,
    imagen_a_matriz,
    leer_png_gris,
    matriz_a_imagen,
)


def test_conversion_conserva_los_pixeles() -> None:
    pixeles = np.array([[20, 30, 210], [25, 180, 220]], dtype=np.uint8)
    original = Image.fromarray(pixeles)

    matriz = imagen_a_matriz(original)
    reconstruida = matriz_a_imagen(matriz)

    np.testing.assert_array_equal(np.array(reconstruida), pixeles)


def test_leer_png_gris_normaliza_los_pixeles(tmp_path: Path) -> None:
    pixeles = np.array([[0, 51, 102], [153, 204, 255]], dtype=np.uint8)
    ruta = tmp_path / "imagen_gris.png"
    Image.fromarray(pixeles).save(ruta)

    resultado = leer_png_gris(ruta)

    esperado = np.array([[0.0, 0.2, 0.4], [0.6, 0.8, 1.0]], dtype=np.float32)
    assert resultado.dtype == np.float32
    np.testing.assert_allclose(resultado, esperado)


@pytest.mark.parametrize(
    ("nombre", "modo", "formato_esperado"),
    [
        ("resonancia.jpg", "RGB", "JPEG"),
        ("resonancia.png", "L", "PNG"),
    ],
)
def test_cargar_imagen_gris(tmp_path: Path, nombre: str, modo: str, formato_esperado: str) -> None:
    ruta = tmp_path / nombre
    imagen = Image.new("L", (3, 2), color=128)
    imagen.convert(modo).save(ruta)

    datos = cargar_imagen_gris(ruta)

    assert datos.source_format == formato_esperado
    assert datos.pixels.shape == (2, 3)
    assert datos.pixels.dtype == np.float32
    np.testing.assert_allclose(datos.pixels, 128 / 255)


def test_cargar_imagen_gris_rechaza_png_ilegible(tmp_path: Path) -> None:
    ruta = tmp_path / "resonancia.png"
    ruta.write_bytes(b"archivo de prueba sin datos de imagen")

    with pytest.raises(UnidentifiedImageError):
        cargar_imagen_gris(ruta)


def test_cargar_imagen_gris_rechaza_modo_rgba(tmp_path: Path) -> None:
    """Comprueba que el lector rechaza un PNG válido con canal de transparencia."""
    ruta = tmp_path / "imagen_con_transparencia.png"

    # El cuarto valor es la opacidad. Pillow guardará el PNG en modo RGBA.
    imagen = Image.new("RGBA", (3, 2), color=(128, 128, 128, 100))
    imagen.save(ruta)

    # Verificamos que el rechazo se deba al modo de color que valida nuestra función.
    with pytest.raises(ValueError, match="modo L o RGB"):
        cargar_imagen_gris(ruta)


def test_rechaza_png_con_un_solo_pixel_de_color(tmp_path: Path) -> None:
    imagen = Image.new("RGB", (3, 2), color=(80, 80, 80))
    imagen.putpixel((2, 1), (255, 0, 0))

    ruta = tmp_path / "un_pixel_rojo.png"
    imagen.save(ruta)

    with pytest.raises(ValueError, match="color"):
        cargar_imagen_gris(ruta)


def test_png_gris_y_rgb_acromatico_conservan_el_mismo_patron(tmp_path: Path) -> None:
    pixeles = np.array([[0, 51, 102], [153, 204, 255]], dtype=np.uint8)
    imagen = Image.fromarray(pixeles)

    ruta_gris = tmp_path / "patron_gris.png"
    ruta_rgb = tmp_path / "patron_rgb.png"
    imagen.save(ruta_gris)
    imagen.convert("RGB").save(ruta_rgb)

    esperado = pixeles.astype(np.float32) / np.float32(255)
    np.testing.assert_array_equal(cargar_imagen_gris(ruta_gris).pixels, esperado)
    np.testing.assert_array_equal(cargar_imagen_gris(ruta_rgb).pixels, esperado)


def test_rechaza_png_gris_con_transparencia_declarada(tmp_path: Path) -> None:
    ruta = tmp_path / "gris_con_transparencia.png"
    imagen = Image.new("L", (3, 2), color=80)
    imagen.save(ruta, transparency=80)

    with pytest.raises(ValueError, match="transparencia"):
        cargar_imagen_gris(ruta)


def test_rechaza_png_rgb_con_transparencia_declarada(tmp_path: Path) -> None:
    ruta = tmp_path / "rgb_con_transparencia.png"
    gris = (80, 80, 80)
    imagen = Image.new("RGB", (3, 2), color=gris)
    imagen.save(ruta, transparency=gris)

    with pytest.raises(ValueError, match="transparencia"):
        cargar_imagen_gris(ruta)


def test_rechaza_png_de_paleta(tmp_path: Path) -> None:
    ruta = tmp_path / "imagen_de_paleta.png"
    imagen = Image.new("P", (3, 2), color=0)
    imagen.putpalette([80, 80, 80])
    imagen.save(ruta)

    with pytest.raises(ValueError, match="modo L o RGB"):
        cargar_imagen_gris(ruta)


@pytest.mark.parametrize("extension", ["png", "jpg"])
def test_rechaza_orientacion_exif_girada(tmp_path: Path, extension: str) -> None:
    ruta = tmp_path / f"imagen_girada.{extension}"
    imagen = Image.new("L", (3, 2), color=80)
    exif = Image.Exif()
    exif[274] = 6
    imagen.save(ruta, exif=exif)

    with pytest.raises(ValueError, match="orientación"):
        cargar_imagen_gris(ruta)


def test_lector_png_rechaza_jpeg_con_extension_png(tmp_path: Path) -> None:
    ruta = tmp_path / "parece_png.png"
    imagen = Image.new("L", (3, 2), color=80)
    imagen.save(ruta, format="JPEG")

    with pytest.raises(UnidentifiedImageError):
        leer_png_gris(ruta)


def test_cargar_imagen_gris_rechaza_bmp_con_extension_png(tmp_path: Path) -> None:
    ruta = tmp_path / "parece_png.png"
    imagen = Image.new("L", (3, 2), color=80)
    imagen.save(ruta, format="BMP")

    with pytest.raises(UnidentifiedImageError):
        cargar_imagen_gris(ruta)


def test_rechaza_png_con_datos_de_pixeles_incompletos(tmp_path: Path) -> None:
    ruta = tmp_path / "imagen_incompleta.png"
    Image.new("L", (3, 2), color=80).save(ruta)

    contenido = ruta.read_bytes()
    inicio_pixeles = contenido.index(b"IDAT") + len(b"IDAT")
    ruta.write_bytes(contenido[:inicio_pixeles])

    with pytest.raises(OSError):
        cargar_imagen_gris(ruta)


@pytest.mark.parametrize("modo", ["L", "RGB"])
def test_jpeg_gris_conserva_los_pixeles_decodificados(tmp_path: Path, modo: str) -> None:
    ruta = tmp_path / "patron.jpg"
    patron = np.array([[10, 80, 230], [45, 160, 200]], dtype=np.uint8)
    Image.fromarray(patron).convert(modo).save(ruta)

    with Image.open(ruta) as referencia:
        gris = referencia if modo == "L" else referencia.getchannel("R")
        esperado = np.array(gris, dtype=np.float32) / np.float32(255)

    datos = cargar_imagen_gris(ruta)

    assert datos.source_format == "JPEG"
    np.testing.assert_array_equal(datos.pixels, esperado)


@pytest.mark.parametrize("lector", [leer_png_gris, cargar_imagen_gris])
@pytest.mark.parametrize("defecto", ["sin_iend", "crc_idat"])
def test_rechaza_png_corrupto(tmp_path: Path, lector, defecto: str) -> None:
    ruta = tmp_path / "gris.png"
    Image.new("L", (3, 2), 80).save(ruta)
    datos = bytearray(ruta.read_bytes())

    if defecto == "sin_iend":
        # Quitamos el bloque que marca el final del PNG.
        assert datos[-8:-4] == b"IEND"
        del datos[-12:]
    else:
        # Alteramos el CRC de IDAT y conservamos los píxeles comprimidos.
        tipo = datos.index(b"IDAT")
        longitud = int.from_bytes(datos[tipo - 4 : tipo], "big")
        datos[tipo + 4 + longitud] ^= 1

    ruta.write_bytes(datos)

    with pytest.raises(OSError):
        lector(ruta)


@pytest.mark.parametrize("lector", [leer_png_gris, cargar_imagen_gris])
def test_rechaza_png_animado(tmp_path: Path, lector) -> None:
    ruta = tmp_path / "animado.png"
    primero = Image.new("L", (3, 2), 80)
    segundo = Image.new("L", (3, 2), 160)
    primero.save(ruta, save_all=True, append_images=[segundo], duration=100, loop=0)

    with Image.open(ruta) as control:
        assert control.n_frames == 2

    with pytest.raises(ValueError, match="estático"):
        lector(ruta)
