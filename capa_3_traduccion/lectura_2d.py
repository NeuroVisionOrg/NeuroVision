"""Lectura 2D de PNG y JPEG escalares desde los bytes recibidos por Control."""

from hashlib import sha256
from io import BytesIO

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageChops

from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import DecodedData
from contratos.geometria import InputGeometry, InputMode

_FIRMA_PNG = b"\x89PNG\r\n\x1a\n"
_FIRMA_JPEG = b"\xff\xd8"

_LONGITUD_IHDR = 13
_FIN_IHDR = 33
_PROFUNDIDAD_8_BITS = 8
_PNG_GRIS = 0
_PNG_RGB = 2
_ORIENTACION_EXIF = 274

# Presupuesto conservador por píxel para los buffers de decodificación y copia.
# En RGB también se extraen y comparan los canales antes de obtener la matriz.
_BYTES_TRABAJO_GRIS = 4
_BYTES_TRABAJO_RGB = 10


def _validar_limites(
    ancho: int,
    alto: int,
    bytes_por_pixel: int,
    limites: DataReadLimits,
) -> None:
    """Comprueba dimensiones y presupuesto antes de materializar los píxeles."""
    if ancho <= 0 or alto <= 0:
        raise DataReadError(DataReadCode.INVALID_IMAGE)

    cantidad = ancho * alto
    if (
        max(ancho, alto) > limites.max_axis_length
        or cantidad > limites.max_domain_elements
        or cantidad * bytes_por_pixel > limites.max_decompressed_bytes
    ):
        raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)


def _revisar_cabecera_png(content: bytes, limites: DataReadLimits) -> None:
    """Lee el IHDR original antes de que Pillow decodifique o reduzca los canales."""
    if (
        len(content) < _FIN_IHDR
        or int.from_bytes(content[8:12], "big") != _LONGITUD_IHDR
        or content[12:16] != b"IHDR"
    ):
        raise DataReadError(DataReadCode.INVALID_IMAGE)

    ancho = int.from_bytes(content[16:20], "big")
    alto = int.from_bytes(content[20:24], "big")
    profundidad = content[24]
    tipo_color = content[25]

    if profundidad != _PROFUNDIDAD_8_BITS or tipo_color not in (_PNG_GRIS, _PNG_RGB):
        raise DataReadError(DataReadCode.UNSUPPORTED_COLOR)

    presupuesto = _BYTES_TRABAJO_GRIS if tipo_color == _PNG_GRIS else _BYTES_TRABAJO_RGB
    _validar_limites(ancho, alto, presupuesto, limites)


def _extraer_intensidades(imagen: Image.Image) -> NDArray[np.uint8]:
    """Conserva el brillo decodificado; un RGB válido tiene tres canales iguales."""
    if imagen.mode not in ("L", "RGB") or "transparency" in imagen.info:
        raise DataReadError(DataReadCode.UNSUPPORTED_COLOR)

    if imagen.getexif().get(_ORIENTACION_EXIF, 1) != 1:
        raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)

    if imagen.mode == "L":
        return np.array(imagen, dtype=np.uint8)

    # getbbox() devuelve None cuando toda la diferencia entre canales es cero.
    with imagen.getchannel("R") as rojo:
        for canal in ("G", "B"):
            with (
                imagen.getchannel(canal) as otro,
                ImageChops.difference(rojo, otro) as diferencia,
            ):
                if diferencia.getbbox() is not None:
                    raise DataReadError(DataReadCode.UNSUPPORTED_COLOR)

        return np.array(rojo, dtype=np.uint8)


def _decodificar_png(content: bytes, limites: DataReadLimits) -> NDArray[np.uint8]:
    _revisar_cabecera_png(content, limites)

    with BytesIO(content) as archivo:
        with Image.open(archivo, formats=("PNG",)) as imagen:
            if imagen.get_format_mimetype() == "image/apng":
                raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
            imagen.verify()

        # Después de verify(), Pillow necesita volver a abrir el PNG para leerlo.
        archivo.seek(0)
        with Image.open(archivo, formats=("PNG",)) as imagen:
            return _extraer_intensidades(imagen)


def _decodificar_jpeg(content: bytes, limites: DataReadLimits) -> NDArray[np.uint8]:
    with BytesIO(content) as archivo, Image.open(archivo, formats=("JPEG",)) as imagen:
        if imagen.mode not in ("L", "RGB"):
            raise DataReadError(DataReadCode.UNSUPPORTED_COLOR)

        # Image.open permite consultar tamaño y modo antes de cargar los píxeles.
        presupuesto = _BYTES_TRABAJO_GRIS if imagen.mode == "L" else _BYTES_TRABAJO_RGB
        _validar_limites(imagen.width, imagen.height, presupuesto, limites)
        return _extraer_intensidades(imagen)


def leer_datos(content: bytes, mode: InputMode, *, limits: DataReadLimits) -> DecodedData:
    """Lee una imagen 2D estática y devuelve intensidades, geometría e identidad."""
    if mode is not InputMode.TWO_D:
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)

    try:
        if content.startswith(_FIRMA_PNG):
            formato = "PNG"
            intensidades = _decodificar_png(content, limits)
        elif content.startswith(_FIRMA_JPEG):
            formato = "JPEG"
            intensidades = _decodificar_jpeg(content, limits)
        else:
            raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
    except Image.DecompressionBombError as error:
        raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT) from error
    except DataReadError:
        raise
    except (OSError, SyntaxError, ValueError, EOFError) as error:
        raise DataReadError(DataReadCode.INVALID_IMAGE) from error

    alto, ancho = intensidades.shape
    geometria = InputGeometry(
        mode=mode,
        original_shape=(alto, ancho),
        work_shape=(alto, ancho),
        source_format=formato,
    )
    return DecodedData(
        geometry=geometria,
        intensities=intensidades,
        source_digest=sha256(content).hexdigest(),
    )


def leer_png_gris_bytes(content: bytes, *, limits: DataReadLimits) -> DecodedData:
    """Entrada específica para PNG; comparte el lector y las validaciones 2D."""
    if not content.startswith(_FIRMA_PNG):
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
    return leer_datos(content, InputMode.TWO_D, limits=limits)
