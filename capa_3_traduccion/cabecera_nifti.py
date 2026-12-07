"""Lectura de la cabecera NIfTI-1 y comprobación de límites para volúmenes 3D."""

from math import prod
from typing import Protocol

import nibabel as nib

from contratos.admision import DataReadCode, DataReadError, DataReadLimits

_TAMANO_CABECERA = 348
_FIRMA_ARCHIVO_UNICO = b"n+1\x00"
_DIMENSIONES_ESPACIALES = 3


class LectorDeBytes(Protocol):
    """Flujo del que se pueden leer bytes, incluido un archivo gzip abierto."""

    def read(self, size: int = -1, /) -> bytes: ...


def _orden_de_bytes(bloque: bytes) -> str:
    """Reconoce el orden de bytes a partir del tamaño declarado de la cabecera."""
    if int.from_bytes(bloque[:4], "little") == _TAMANO_CABECERA:
        return "<"
    if int.from_bytes(bloque[:4], "big") == _TAMANO_CABECERA:
        return ">"
    raise DataReadError(DataReadCode.INVALID_IMAGE)


def leer_cabecera_nifti_3d(
    archivo: LectorDeBytes,
    *,
    limits: DataReadLimits,
) -> nib.Nifti1Header:
    """Lee los primeros 348 bytes y valida la forma, el tipo y el tamaño del volumen."""
    bloque = archivo.read(_TAMANO_CABECERA)
    if len(bloque) != _TAMANO_CABECERA:
        raise DataReadError(DataReadCode.INVALID_IMAGE)

    if bloque[-4:] != _FIRMA_ARCHIVO_UNICO:
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)

    orden = _orden_de_bytes(bloque)

    # NiBabel 5.5.0 no declara los tipos de este constructor.
    cabecera = nib.Nifti1Header(  # type: ignore[no-untyped-call]
        binaryblock=bloque,
        endianness=orden,
        check=False,
    )

    dimensiones = cabecera["dim"]
    if int(dimensiones[0]) != _DIMENSIONES_ESPACIALES:
        raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)

    forma = tuple(int(eje) for eje in dimensiones[1:4])
    if any(eje <= 0 for eje in forma):
        raise DataReadError(DataReadCode.INVALID_IMAGE)

    try:
        # NiBabel obtiene el tipo de los vóxeles a partir de la cabecera.
        tipo = cabecera.get_data_dtype()  # type: ignore[no-untyped-call]
    except nib.spatialimages.HeaderDataError as error:
        raise DataReadError(DataReadCode.INVALID_IMAGE) from error

    if tipo.kind not in {"i", "u", "f"}:
        raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)

    if int(cabecera["bitpix"]) != tipo.itemsize * 8:
        raise DataReadError(DataReadCode.INVALID_IMAGE)

    cantidad = prod(forma)
    bytes_de_voxeles = cantidad * tipo.itemsize
    if (
        max(forma) > limits.max_axis_length
        or cantidad > limits.max_domain_elements
        or bytes_de_voxeles > limits.max_decompressed_bytes
    ):
        raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)

    return cabecera
