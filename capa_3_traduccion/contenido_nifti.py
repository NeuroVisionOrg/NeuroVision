"""Prepara los bytes de un NIfTI-1 simple o comprimido para leer sus vóxeles."""

import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from gzip import GzipFile
from io import BytesIO
from math import isfinite
from typing import BinaryIO

import nibabel as nib

from contratos.admision import DataReadCode, DataReadError, DataReadLimits

from .cabecera_nifti import leer_cabecera_nifti_3d

_FIRMA_GZIP = b"\x1f\x8b"
_INICIO_MINIMO_DATOS = 352
_TAMANO_BLOQUE = 64 * 1024


def _fin_de_voxeles(cabecera: nib.Nifti1Header) -> int:
    """Calcula la posición que sigue al último vóxel de una cabecera ya validada."""
    inicio = float(cabecera["vox_offset"])
    if not isfinite(inicio) or not inicio.is_integer() or inicio < _INICIO_MINIMO_DATOS:
        raise DataReadError(DataReadCode.INVALID_IMAGE)

    # dim[0] indica cuántos ejes hay. dim[1], dim[2] y dim[3] son sus tamaños.
    dimensiones = cabecera["dim"]
    cantidad = int(dimensiones[1]) * int(dimensiones[2]) * int(dimensiones[3])

    # La lectura de la cabecera ya verificó el tipo y los bits de cada vóxel.
    bytes_por_voxel = int(cabecera["bitpix"]) // 8
    return int(inicio) + cantidad * bytes_por_voxel


@contextmanager
def abrir_contenido_nifti(
    content: bytes,
    *,
    limits: DataReadLimits,
) -> Iterator[tuple[BinaryIO, nib.Nifti1Header]]:
    """Entrega un flujo NIfTI descomprimido en posición cero y su cabecera validada.

    En archivos gzip, aplica el límite mientras lee los bloques descomprimidos.
    El flujo permanece abierto durante el bloque `with` de quien lo utiliza.
    """
    with BytesIO(content) as origen:
        if not content.startswith(_FIRMA_GZIP):
            cabecera = leer_cabecera_nifti_3d(origen, limits=limits)
            fin = _fin_de_voxeles(cabecera)

            if max(fin, len(content)) > limits.max_decompressed_bytes:
                raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)
            if len(content) < fin:
                raise DataReadError(DataReadCode.INVALID_IMAGE)

            origen.seek(0)
            yield origen, cabecera
            return

        with BytesIO() as preparado:
            try:
                with GzipFile(fileobj=origen, mode="rb") as comprimido:
                    cabecera = leer_cabecera_nifti_3d(comprimido, limits=limits)
                    fin = _fin_de_voxeles(cabecera)
                    if fin > limits.max_decompressed_bytes:
                        raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)

                    preparado.write(cabecera.binaryblock)

                    while True:
                        disponible = limits.max_decompressed_bytes - preparado.tell()
                        bloque = comprimido.read(min(_TAMANO_BLOQUE, disponible + 1))
                        if len(bloque) > disponible:
                            raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)
                        if not bloque:
                            break
                        preparado.write(bloque)

            except (OSError, EOFError, zlib.error) as error:
                raise DataReadError(DataReadCode.INVALID_IMAGE) from error

            if preparado.tell() < fin:
                raise DataReadError(DataReadCode.INVALID_IMAGE)

            preparado.seek(0)
            yield preparado, cabecera
