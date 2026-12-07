from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from contratos.imagen import ImageData

DIMENSIONES_IMAGEN_GRIS = 2


def imagen_a_matriz(imagen: Image.Image) -> NDArray[np.float32]:
    """Convierte una imagen gris de 8 bits en una matriz de intensidades entre 0 y 1."""
    if imagen.mode != "L":
        raise ValueError("Se esperaba una imagen en escala de grises de 8 bits.")

    pixeles = np.array(imagen, dtype=np.float32)
    return pixeles / np.float32(255.0)


def matriz_a_imagen(matriz: NDArray[np.float32]) -> Image.Image:
    """Reconstruye una imagen gris de 8 bits a partir de una matriz normalizada."""
    if matriz.ndim != DIMENSIONES_IMAGEN_GRIS or matriz.size == 0:
        raise ValueError("Se esperaba una matriz de píxeles de dos dimensiones, con datos.")

    if not np.isfinite(matriz).all():
        raise ValueError("La matriz contiene valores no finitos.")

    if np.any(matriz < 0) or np.any(matriz > 1):
        raise ValueError("Las intensidades deben estar entre 0 y 1.")

    pixeles = np.rint(matriz * 255).astype(np.uint8)
    return Image.fromarray(pixeles)


def _leer_pixeles_grises(imagen: Image.Image) -> NDArray[np.float32]:
    """Valida una imagen abierta y obtiene sus intensidades grises normalizadas."""
    if imagen.mode not in ("L", "RGB"):
        raise ValueError("Se esperaba una imagen de 8 bits en modo L o RGB.")

    if "transparency" in imagen.info:
        raise ValueError("La imagen declara transparencia y no se admite.")

    if imagen.getexif().get(274, 1) != 1:
        raise ValueError("La orientación EXIF de la imagen no se admite.")

    if imagen.mode == "L":
        return imagen_a_matriz(imagen)

    rojo, verde, azul = imagen.split()
    if not (
        np.array_equal(np.asarray(rojo), np.asarray(verde))
        and np.array_equal(np.asarray(rojo), np.asarray(azul))
    ):
        raise ValueError("La imagen contiene color. Se requieren canales RGB iguales.")

    return imagen_a_matriz(rojo)


def _cargar_gris(ruta: Path, formatos: tuple[str, ...]) -> ImageData:
    """Comprueba el PNG antes de decodificar sus píxeles."""
    with ruta.open("rb") as archivo:
        with Image.open(archivo, formats=formatos) as imagen:
            formato = imagen.format
            if formato is None:
                raise ValueError("No se pudo identificar el formato de la imagen.")

            if formato == "PNG":
                if imagen.get_format_mimetype() == "image/apng":
                    raise ValueError("Se requiere un PNG estático.")

                try:
                    imagen.verify()
                except (OSError, SyntaxError) as error:
                    raise OSError("PNG dañado.") from error
            else:
                pixeles = _leer_pixeles_grises(imagen)

        if formato == "PNG":
            archivo.seek(0)
            with Image.open(archivo, formats=("PNG",)) as verificada:
                pixeles = _leer_pixeles_grises(verificada)

    return ImageData(
        pixels=pixeles,
        source_format=formato,
        normalization="Intensidad de 8 bits dividida entre 255",
    )


def leer_png_gris(ruta: Path) -> NDArray[np.float32]:
    return cargar_png_gris(ruta).pixels


def cargar_png_gris(ruta: Path) -> ImageData:
    return _cargar_gris(ruta, ("PNG",))


def cargar_imagen_gris(ruta: Path) -> ImageData:
    return _cargar_gris(ruta, ("JPEG", "PNG"))
